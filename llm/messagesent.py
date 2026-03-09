"""
使用 wxauto 方案（推荐 - Windows系统）
优点：稳定、不会被封号、使用PC微信客户端
需要安装：pip install wxauto requests
需要：Windows系统 + PC微信客户端
"""
from wxauto import WeChat
import requests
import time

# Ollama配置
OLLAMA_API_URL = "http://localhost:11434/api/chat"
MODEL_NAME = "xiaodu:latest"

# 配置项
REPLY_DELAY = 1  # 回复延迟（秒），模拟真人打字
WHITELIST = []  # 白名单好友（为空则回复所有人）
BLACKLIST = []  # 黑名单好友

# 存储对话历史
conversation_history = {}


def call_ollama(prompt, user_id):
    """调用Ollama本地模型"""
    try:
        if user_id not in conversation_history:
            conversation_history[user_id] = []

        conversation_history[user_id].append({
            "role": "user",
            "content": prompt
        })

        # 保持历史在20条以内
        if len(conversation_history[user_id]) > 20:
            conversation_history[user_id] = conversation_history[user_id][-20:]

        payload = {
            "model": MODEL_NAME,
            "messages": conversation_history[user_id],
            "stream": False
        }

        response = requests.post(OLLAMA_API_URL, json=payload, timeout=60)

        if response.status_code == 200:
            result = response.json()
            assistant_message = result['message']['content']

            conversation_history[user_id].append({
                "role": "assistant",
                "content": assistant_message
            })

            return assistant_message
        else:
            return None

    except Exception as e:
        print(f"❌ Ollama调用错误: {e}")
        return None


def should_reply(sender, content):
    """判断是否应该回复该消息"""
    if sender in ['self', 'Self', 'me', '自己']:
        return False
    if sender in ['system', 'System', '系统']:
        return False
    if not content or not content.strip():
        return False

    system_keywords = ['撤回了一条消息', '开启了朋友验证', '你已添加', '加入了群聊', '修改群名为']
    if any(keyword in content for keyword in system_keywords):
        return False

    if content.startswith('[') and content.endswith(']'):
        allowed_types = []  # 可以允许的特殊消息类型
        if not any(t in content for t in allowed_types):
            return False

    if len(content) > 500:
        return False

    if sender in BLACKLIST:
        return False

    if WHITELIST and sender not in WHITELIST:
        return False

    return True


def main():
    """主函数"""
    print("=" * 60)
    print("微信 Ollama 机器人 (WxAuto版)")
    print(f"使用模型: {MODEL_NAME}")
    print(f"Ollama API: {OLLAMA_API_URL}")
    print("=" * 60)

    # 测试Ollama连接
    try:
        test_response = requests.get("http://localhost:11434/api/tags", timeout=5)
        if test_response.status_code == 200:
            models = test_response.json()
            print(f"✓ Ollama连接成功")
            available_models = [m['name'] for m in models['models']]
            print(f"✓ 可用模型: {available_models}")

            if MODEL_NAME not in available_models:
                print(f"⚠️  警告: 模型 {MODEL_NAME} 未找到")
                print(f"   请修改 MODEL_NAME 为以上可用模型之一")
                return
        else:
            print("✗ Ollama连接失败")
            return
    except Exception as e:
        print(f"✗ 无法连接到Ollama: {e}")
        print("   请先启动Ollama: ollama serve")
        return

    print("\n配置信息:")
    print(f"- 回复延迟: {REPLY_DELAY}秒")
    print(f"- 白名单: {WHITELIST if WHITELIST else '无（回复所有人）'}")
    print(f"- 黑名单: {BLACKLIST if BLACKLIST else '无'}")
    print(f"- 过滤: 系统消息、表情、撤回通知、超长消息")

    print("\n" + "=" * 60)
    print("正在连接微信客户端...")
    print("请确保：")
    print("1. PC微信已登录")
    print("2. 微信窗口可以最小化但不要关闭")
    print("=" * 60)

    try:
        wx = WeChat()
        print("\n✓ 微信客户端连接成功！")
        print("✓ 机器人已就绪，开始监听消息...\n")
        print("💡 提示：机器人只会回复好友发来的文本消息\n")

        messages=wx.GetAllMessage()
        l=len(messages)
        last_msg=messages[l-1]
        print(last_msg)
        while True:
            try:
                msgs = wx.GetAllMessage()
                if msgs[-1].content!=last_msg.content:
                    msg=msgs[-1]
                    if should_reply(msg.sender,msg.content):
                    # 调用 AI 生成回复
                        reply = call_ollama(msg.content, msg.sender)
                        if reply:
                            time.sleep(REPLY_DELAY)
                            wx.ChatWith(msg.sender)
                            wx.SendMsg(reply)
                            print(msg.content)
                            print(f"回复 {msg.sender}: {reply[:80]}{'...' if len(reply) > 80 else ''}")

            except Exception as e:
                print(f"监听消息出错: {e}")
                time.sleep(5)

    except Exception as e:
        print(f"\n❌ 错误: {e}")
        print("\n可能的原因：")
        print("1. PC微信未登录或未打开")
        print("2. 需要以管理员身份运行此脚本")
        print("3. 微信版本不兼容")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n\n👋 机器人已停止运行")
    except Exception as e:
        print(f"\n❌ 程序异常: {e}")
