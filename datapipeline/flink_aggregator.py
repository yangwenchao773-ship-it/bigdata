from pyflink.datastream import StreamExecutionEnvironment, RuntimeExecutionMode
from pyflink.datastream.connectors.kafka import FlinkKafkaConsumer, FlinkKafkaProducer
from pyflink.common.serialization import SimpleStringSchema, SerializationSchema
from pyflink.datastream.functions import MapFunction, FlatMapFunction, KeyedProcessFunction, RuntimeContext
from pyflink.datastream.state import ValueStateDescriptor
from pyflink.common.typeinfo import Types
import json
from datetime import datetime
from collections import Counter
import jieba
import jieba.analyse

# 初始化jieba
jieba.setLogLevel(jieba.logging.INFO)


class CanalJsonParser(MapFunction):
    """解析Canal JSON格式数据，提取浏览历史记录"""
    def map(self, value):
        try:
            canal_data = json.loads(value)
            
            # 只处理INSERT事件
            if canal_data.get('type') != 'INSERT':
                return None
            
            # 提取data字段中的浏览记录
            data_list = canal_data.get('data', [])
            if not data_list:
                return None
            
            # 处理第一条记录（通常Canal每次只包含一条记录）
            record = data_list[0]
            
            visit_time = record.get('visit_time')
            title = record.get('title', '').strip()
            content = record.get('content', '').strip()
            
            # 如果title和content都为空，跳过
            if not title and not content:
                return None
            
            # 解析时间
            try:
                if visit_time:
                    if 'T' in visit_time:
                        event_time = datetime.fromisoformat(visit_time.replace('Z', '+00:00'))
                    else:
                        event_time = datetime.strptime(visit_time, '%Y-%m-%d %H:%M:%S')
                else:
                    event_time = datetime.now()
            except Exception as e:
                print(f"时间解析错误: {e}, 使用当前时间")
                event_time = datetime.now()
            
            return {
                'event_time': event_time,
                'keyword': 'global',
                'title': title,
                'content': content
            }
                
        except Exception as e:
            print(f"解析错误: {e}, 数据: {value}")
        
        return None


class JiebaKeywordExtractor(FlatMapFunction):
    """使用jieba提取关键词"""
    
    def __init__(self, topK=20):
        self.topK = topK
        self.stop_words = set()
    
    def open(self, runtime_context):
        # 可以在这里加载停用词
        pass
    
    def flat_map(self, value):
        if value is None:
            return
        
        try:
            # 合并标题和内容
            text = f"{value['title']} {value['content']}"
            
            # 使用jieba提取关键词
            keywords_with_weight = jieba.analyse.extract_tags(
                text, 
                topK=self.topK, 
                withWeight=True
            )
            
            for keyword, weight in keywords_with_weight:
                # 过滤单字和停用词
                if keyword not in self.stop_words and len(keyword) > 1:
                    yield {
                        'event_time': value['event_time'],
                        'keyword': keyword,
                        'weight': weight,
                        'title': value['title']
                    }
                    
        except Exception as e:
            print(f"关键词提取错误: {e}")


class GlobalKeywordProcessor(KeyedProcessFunction):
    """全局关键词聚合处理器"""

    def __init__(self):
        self.accumulator_state = None

    def open(self, runtime_context: RuntimeContext):
        # 状态描述符：存储关键词统计信息
        accumulator_descriptor = ValueStateDescriptor(
            "keyword_accumulator_state", 
            Types.PICKLED_BYTE_ARRAY()
        )
        self.accumulator_state = runtime_context.get_state(accumulator_descriptor)

    def process_element(self, value, ctx):
        # 1. 获取当前状态
        current_accumulator = self.accumulator_state.value()
        if current_accumulator is None:
            current_accumulator = {
                'keyword_stats': {},
                'total_records': 0
            }
        
        # 2. 更新累加器
        keyword = value['keyword']
        weight = value['weight']
        title = value['title']
        
        if keyword not in current_accumulator['keyword_stats']:
            current_accumulator['keyword_stats'][keyword] = {
                'count': 0,
                'total_weight': 0.0,
                'titles': set()
            }
        
        current_accumulator['keyword_stats'][keyword]['count'] += 1
        current_accumulator['keyword_stats'][keyword]['total_weight'] += weight
        if title:
            current_accumulator['keyword_stats'][keyword]['titles'].add(title)
        
        current_accumulator['total_records'] += 1
        
        # 3. 更新状态
        self.accumulator_state.update(current_accumulator)
        
        # 4. 计算Top 5关键词
        keyword_list = []
        for kw, stats in current_accumulator['keyword_stats'].items():
            avg_weight = stats['total_weight'] / stats['count'] if stats['count'] > 0 else 0
            keyword_list.append({
                'keyword': kw,
                'count': stats['count'],
                'avg_weight': round(avg_weight, 4),
                'sample_titles': list(stats['titles'])[:3]
            })
        
        # 按出现次数排序，取Top 5
        keyword_list.sort(key=lambda x: x['count'], reverse=True)
        top_keywords = keyword_list[:5]
        
        # 5. 格式化输出
        output = {
            'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'total_records': current_accumulator['total_records'],
            'unique_keywords': len(current_accumulator['keyword_stats']),
            'top_keywords': top_keywords
        }
        
        # 6. 输出JSON字符串 - 使用 return 而不是 yield
        return json.dumps(output, ensure_ascii=False, indent=2)


class JsonSerializationSchema(SerializationSchema):
    """JSON序列化器"""
    def serialize(self, element):
        if isinstance(element, str):
            return element.encode('utf-8')
        return json.dumps(element, ensure_ascii=False).encode('utf-8')


def main():
    # 配置参数
    KAFKA_BOOTSTRAP_SERVERS = '192.168.128.130:9092'
    INPUT_TOPIC = 'brows'
    OUTPUT_TOPIC = 'brows_keys'
    TOP_KEYWORDS = 20
    
    print(f"Starting Flink job: Browsing History Keyword Analysis (Continuous)")
    print(f"  - Input Topic: {INPUT_TOPIC}")
    print(f"  - Output Topic: {OUTPUT_TOPIC}")
    print(f"  - Aggregation Type: Continuous Global State")
    print(f"  - Top Keywords: {TOP_KEYWORDS}")
    
    # 创建执行环境
    env = StreamExecutionEnvironment.get_execution_environment()
    env.set_runtime_mode(RuntimeExecutionMode.STREAMING)
    env.set_parallelism(2)
    
    # 配置Kafka消费者
    kafka_consumer = FlinkKafkaConsumer(
        topics=[INPUT_TOPIC],
        deserialization_schema=SimpleStringSchema(),
        properties={
            'bootstrap.servers': KAFKA_BOOTSTRAP_SERVERS,
            'group.id': 'flink_browsing_history_analyzer',
            'auto.offset.reset': 'latest',
            'enable.auto.commit': 'true',
            'auto.commit.interval.ms': '5000'
        }
    )
    
    # 数据处理流程
    result = (
        env.add_source(kafka_consumer)
        .name("Kafka Source")
        
        # 1. 解析Canal JSON数据
        .map(CanalJsonParser())
        .name("Parse Canal JSON")
        
        # 2. 过滤空数据
        .filter(lambda x: x is not None)
        .name("Filter Null Records")
        
        # 3. 提取关键词（使用jieba）
        .flat_map(JiebaKeywordExtractor(topK=TOP_KEYWORDS))
        .name("Extract Keywords with Jieba")
        
        # 4. 按固定key分组（实现全局聚合）
        .key_by(lambda x: "global")
        
        # 5. 使用KeyedProcessFunction进行持续聚合
        .process(GlobalKeywordProcessor()) 
        .name("Global Continuous Aggregation")
    )
    
    # 配置Kafka生产者 - 使用SimpleStringSchema代替自定义序列化器
    producer_properties = {
        'bootstrap.servers': KAFKA_BOOTSTRAP_SERVERS,
        'acks': '1',
        'retries': '3',
        'compression.type': 'snappy'
    }
    
    kafka_producer = FlinkKafkaProducer(
        OUTPUT_TOPIC,
        SimpleStringSchema(),
        producer_properties
    )
    
    # 输出到Kafka
    result.add_sink(kafka_producer).name("Kafka Sink")
    
    # 同时打印到控制台（用于调试）
    result.print()
    
    # 执行作业
    print("\n🚀 Starting Flink Streaming Job...")
    env.execute('Browsing History Keyword Analyzer with Continuous State')


if __name__ == '__main__':
    main()