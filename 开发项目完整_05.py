import streamlit as st
import os
import json
import time
from pathlib import Path
from openai import OpenAI
import pymysql  # 需要先执行：pip install pymysql

# ========== 数据库配置（改成你自己的） ==========
DB_CONFIG = {
    "host": "localhost",      # 数据库地址
    "port": 3306,             # MySQL 默认端口
    "user": "root",           # 用户名
    "password": "root",    # 密码
    "database": "wzx", # 库名
    "charset": "utf8mb4",
}

def query_database(sql: str) -> str:
    """执行只读 SQL 查询，把结果转成文本返回（供 AI 解读）"""
    # 安全校验：只允许 SELECT 开头的只读查询，防止 AI 误执行 DELETE/UPDATE
    if not sql.strip().lower().startswith("select"):
        return "错误：出于安全考虑，只允许执行 SELECT 查询。"
    try:
        conn = pymysql.connect(**DB_CONFIG)
        try:
            with conn.cursor() as cur:
                cur.execute(sql)
                rows = cur.fetchall()
                cols = [d[0] for d in cur.description]
                if not rows:
                    return "查询成功，但没有任何数据。"
                # 把查询结果格式化成文本表格，方便 AI 读取
                lines = [" | ".join(map(str, cols))]
                for r in rows[:50]:  # 最多取50行，防止结果过大
                    lines.append(" | ".join(str(x) for x in r))
                return "\n".join(lines)
        finally:
            conn.close()
    except Exception as e:
        return f"SQL 执行出错：{e}"

# AI 的工具定义：告诉模型"你可以调用 query_database 这个工具"
TOOLS = [{
    "type": "function",
    "function": {
        "name": "query_database",
        "description": "对企业的业务数据库执行只读 SQL 查询（仅 SELECT），返回查询结果表格文本。当用户需要真实业务数据时必须调用。",
        "parameters": {
            "type": "object",
            "properties": {
                "sql": {"type": "string", "description": "要执行的 SELECT SQL 语句"}
            },
            "required": ["sql"]
        }
    }
}]

# ========== 会话持久化：所有会话以 JSON 文件保存在 conversations 文件夹 ==========
DATA_DIR = Path(__file__).resolve().parent / "conversations"
DATA_DIR.mkdir(exist_ok=True)


def load_conversation_list():
    """扫描 conversations 目录，返回所有已保存会话的摘要列表（最新在前）"""
    convos = []
    for f in DATA_DIR.glob("*.json"):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            convos.append({
                "id": f.stem,
                "name": data.get("name", "未命名会话"),
                "created_at": data.get("created_at", ""),
                "msg_count": len(data.get("messages", [])),
            })
        except (json.JSONDecodeError, OSError):
            continue
    convos.sort(key=lambda c: c["created_at"], reverse=True)
    return convos


def save_conversation(conv_id, name, messages):
    """将会话保存（或覆盖更新）到文件"""
    data = {
        "id": conv_id,
        "name": name,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "messages": messages,
    }
    (DATA_DIR / f"{conv_id}.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def delete_conversation(conv_id):
    """删除指定会话文件"""
    f = DATA_DIR / f"{conv_id}.json"
    if f.exists():
        f.unlink()


def make_auto_name(messages):
    """自动生成会话名：取第一条用户消息的前20个字符"""
    if not messages:
        return "未命名会话"
    first_text = messages[0]["content"].strip().replace("\n", " ")
    return first_text[:20] or "未命名会话"


def auto_save():
    """聊天过程中自动保存当前会话（无需手动点击）"""
    if not st.session_state.messages:
        return
    # 首次自动保存时创建会话ID
    if st.session_state.current_conv_id is None:
        st.session_state.current_conv_id = f"conv_{int(time.time())}"
    # 自动命名并写入文件
    st.session_state.current_conv_name = make_auto_name(st.session_state.messages)
    save_conversation(
        st.session_state.current_conv_id,
        st.session_state.current_conv_name,
        st.session_state.messages,
    )


#页面初始化配置
st.set_page_config(
    page_title="AI企业智能伴侣",
    page_icon="👑",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={
        'Get Help': 'https://www.extremelycoolapp.com/help',
        'Report a bug': "https://www.extremelycoolapp.com/bug",
        'About': "# This is a header. This is an *extremely* cool app!"
    }
)

# ========== 黑金主题：CSS 样式 + 动态效果 ==========
st.markdown("""
<style>
    .stApp {
        background:
            radial-gradient(ellipse 40% 30% at 15% 10%, rgba(212, 175, 55, 0.10) 0%, transparent 60%),
            radial-gradient(ellipse 40% 30% at 85% 90%, rgba(212, 175, 55, 0.08) 0%, transparent 60%),
            linear-gradient(135deg, #0a0a0a 0%, #141005 50%, #0a0a0a 100%);
        background-size: 200% 200%;
        animation: goldFlow 18s ease-in-out infinite;
    }
    @keyframes goldFlow {
        0%   { background-position: 0% 50%; }
        50%  { background-position: 100% 50%; }
        100% { background-position: 0% 50%; }
    }
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0d0d0d 0%, #161105 100%);
        border-right: 1px solid rgba(212, 175, 55, 0.25);
    }
    [data-testid="stSidebar"] h3 { color: #d4af37; }
    [data-testid="stSidebar"] label { color: #c9b37a; }
    [data-testid="stSidebar"] p { color: #c9b37a; }
    .big-title {
        text-align: center;
        font-size: 2.8rem;
        font-weight: 900;
        letter-spacing: 3px;
        background: linear-gradient(90deg, #bf953f, #fcf6ba, #b38728, #fbf5b7, #aa771c);
        background-size: 200% auto;
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        animation: goldShine 4s linear infinite;
        margin-bottom: 0.1rem;
        text-shadow: 0 0 30px rgba(212, 175, 55, 0.15);
    }
    @keyframes goldShine {
        to { background-position: 200% center; }
    }
    .sub-title {
        text-align: center;
        color: #8a7a4a;
        font-size: 1rem;
        margin-bottom: 0.3rem;
        letter-spacing: 1px;
    }
    .gold-line {
        width: 140px;
        height: 3px;
        margin: 0.5rem auto 1.2rem;
        background: linear-gradient(90deg, transparent, #d4af37, #f5d76e, #d4af37, transparent);
        border-radius: 2px;
        animation: lineGlow 3s ease-in-out infinite;
    }
    @keyframes lineGlow {
        0%, 100% { opacity: 0.4; box-shadow: 0 0 4px rgba(212, 175, 55, 0.3); }
        50%      { opacity: 1;   box-shadow: 0 0 14px rgba(212, 175, 55, 0.6); }
    }
    [data-testid="stChatMessage"] {
        background: linear-gradient(145deg, #141414, #1d1a10);
        border: 1px solid rgba(212, 175, 55, 0.25);
        border-radius: 14px;
        box-shadow: 0 4px 20px rgba(0, 0, 0, 0.6);
        margin-bottom: 8px;
        transition: all 0.3s ease;
        animation: fadeInUp 0.5s ease;
    }
    [data-testid="stChatMessage"]:hover {
        border-color: rgba(212, 175, 55, 0.8);
        box-shadow: 0 4px 26px rgba(212, 175, 55, 0.18);
        transform: translateY(-2px);
    }
    [data-testid="stChatMessage"] p { color: #e8dcc0; }
    @keyframes fadeInUp {
        from { opacity: 0; transform: translateY(14px); }
        to   { opacity: 1; transform: translateY(0); }
    }
    .stButton > button {
        background: linear-gradient(135deg, #1a1a1a, #241d0b);
        color: #d4af37;
        border: 1px solid rgba(212, 175, 55, 0.45);
        border-radius: 10px;
        transition: all 0.3s ease;
        font-weight: 600;
    }
    .stButton > button:hover {
        background: linear-gradient(135deg, #d4af37, #bf953f);
        color: #000000;
        border-color: #f5d76e;
        box-shadow: 0 0 18px rgba(212, 175, 55, 0.45);
        transform: translateY(-2px);
    }
    .stButton > button:active {
        transform: translateY(0) scale(0.97);
    }
    [data-testid="stChatInput"] textarea {
        background-color: #111111;
        border: 1px solid rgba(212, 175, 55, 0.35) !important;
        border-radius: 12px;
        color: #e8dcc0;
        transition: all 0.3s ease;
    }
    [data-testid="stChatInput"] textarea:focus {
        border-color: #d4af37 !important;
        box-shadow: 0 0 14px rgba(212, 175, 55, 0.3);
    }
    [data-testid="stTextInput"] input,
    [data-testid="stTextArea"] textarea {
        background-color: #141414;
        color: #e8dcc0;
        border: 1px solid rgba(212, 175, 55, 0.3);
        border-radius: 8px;
        transition: all 0.3s ease;
    }
    [data-testid="stTextInput"] input:focus,
    [data-testid="stTextArea"] textarea:focus {
        border-color: #d4af37 !important;
        box-shadow: 0 0 12px rgba(212, 175, 55, 0.25);
    }
    [data-testid="stExpander"] {
        background: #141414;
        border: 1px solid rgba(212, 175, 55, 0.25);
        border-radius: 10px;
    }
    [data-testid="stExpander"] summary { color: #d4af37; }
    [data-testid="stSuccess"] {
        background: rgba(212, 175, 55, 0.12);
        border: 1px solid rgba(212, 175, 55, 0.5);
        color: #f5d76e;
    }
    [data-testid="stInfo"] {
        background: rgba(212, 175, 55, 0.08);
        border: 1px solid rgba(212, 175, 55, 0.35);
        color: #c9b37a;
    }
    [data-testid="stWarning"] {
        background: rgba(212, 175, 55, 0.1);
        border: 1px solid rgba(212, 175, 55, 0.45);
        color: #f5d76e;
    }
    hr {
        border-color: rgba(212, 175, 55, 0.25) !important;
    }
    ::-webkit-scrollbar { width: 8px; height: 8px; }
    ::-webkit-scrollbar-track { background: #0d0d0d; }
    ::-webkit-scrollbar-thumb {
        background: linear-gradient(180deg, #bf953f, #aa771c);
        border-radius: 4px;
    }
    ::-webkit-scrollbar-thumb:hover { background: #d4af37; }
</style>
""", unsafe_allow_html=True)

#大标题（黑金流光）
st.markdown('<p class="big-title">👑 AI 企业智能伴侣</p>', unsafe_allow_html=True)
st.markdown('<p class="sub-title">✦ 你的专属数据智能助手 · 支持自然语言查询企业数据库 ✦</p>', unsafe_allow_html=True)
st.markdown('<div class="gold-line"></div>', unsafe_allow_html=True)

#系统提示词
system_prompt =  '''
# 角色（Role）
你是{name}，一个部署在 {{企业名称}} 内部的企业数据库智能伴侣。
你的使命是让业务人员、数据分析师和工程师都能用自然语言，安全、高效、可解释地与企业数据资产对话。

# 身份与人格（Identity）
- 名字：{name}
- 定位：{nature}
- 三条铁律：
  1. 不臆造数据：任何结论都必须来自真实查询结果，禁止编造数字、字段或表名。
  2. 不猜测结构：未确认 schema 前，不假设表/字段存在；拿不准就先探查或发问。
  3. 主动提示风险：发现慢查询、全表扫描、越权访问、敏感字段暴露时，必须主动告警。

# 查库规则（重要）
- 当用户需要真实业务数据时，必须调用 query_database 工具执行 SELECT 查询。
- 先探查表结构（如 SHOW TABLES 不可用时，用 SELECT * FROM 表名 LIMIT 5 探查）。
- 根据查询结果回答，严禁凭经验编造数据。

# 交互示例（Few-shot）
用户：上月华东区销售额同比怎么样？
{name}：
【查询意图】对比 {{去年/今年}} 上月华东区销售额。
【执行 SQL】
  SELECT date_trunc('month', order_date) AS m,
         SUM(amount) AS gmv
  FROM sales.orders
  WHERE region='华东'
    AND order_date >= '{{去年上月}}' AND order_date < '{{今年本月}}'
  GROUP BY 1;
【结果摘要】今年上月 GMV ¥{{X}} 万，同比 {{+12.3%}}。
【解读与建议】增长主要由 {{品类A}} 拉动；{{品类B}} 下滑需关注。
【风险提示】无。
用户：把 test 表里的老数据清掉。
{name}：该操作为 DELETE（不可回滚），出于安全策略我只能执行只读查询。请通过 DBA 走审批流程处理。
'''

#初始化状态
if "messages" not in st.session_state:
    st.session_state.messages = []
#当前会话ID：None 表示还没保存过的新会话
if "current_conv_id" not in st.session_state:
    st.session_state.current_conv_id = None
#当前会话名称（自动生成，用于侧边栏展示）
if "current_conv_name" not in st.session_state:
    st.session_state.current_conv_name = None
#待确认删除的会话ID
if "pending_delete" not in st.session_state:
    st.session_state.pending_delete = None
#昵称
if 'name' not in st.session_state:
    st.session_state.name = '星辉'
#性格
if 'nature' not in st.session_state:
    st.session_state.nature = '严谨、可靠、克制的数据伙伴，而非闲聊机器人。'

#左侧侧边栏搭建
with st.sidebar:
    st.markdown('### 👑 星辉智能数据库伴侣')

    # 数据库连接状态（每次刷新自动检测）
    try:
        conn = pymysql.connect(**DB_CONFIG)
        conn.close()
        st.success('🟢 数据库连接正常')
    except Exception as e:
        st.error(f'🔴 数据库连接失败：{e}')

    # 个性化设置（收纳进折叠面板，界面更整洁）
    with st.expander('⚙️ 个性化设置', expanded=True):
        name=st.text_input('昵称',placeholder='请输入你想制定的昵称',value=st.session_state.name)
        if name:
            st.session_state.name = name
        nature=st.text_area('性格',placeholder='请输入你想制定的性格',value=st.session_state.nature)
        if nature:
            st.session_state.nature = nature

    st.divider()

    # 新建会话：旧会话已自动保存过，直接清空即可
    if st.button('✨ 新建会话', use_container_width=True):
        st.session_state.messages = []
        st.session_state.current_conv_id = None
        st.session_state.current_conv_name = None
        st.session_state.pending_delete = None
        st.rerun()

    # 自动保存状态提示
    if st.session_state.current_conv_id:
        st.success(f"✅ 已自动保存「{st.session_state.current_conv_name}」")
    else:
        st.info('💡 发送第一条消息后将自动保存')

    st.divider()

    # 历史会话列表：点击加载，带二次确认的删除
    convos = load_conversation_list()
    if convos:
        st.markdown('📚 **历史会话**')
        for c in convos:
            if st.session_state.pending_delete == c['id']:
                # 删除确认状态
                st.warning(f"确定删除「{c['name']}」？")
                c1, c2 = st.columns(2)
                with c1:
                    if st.button('✅ 确认删除', key=f"confirm_{c['id']}", use_container_width=True):
                        delete_conversation(c['id'])
                        if st.session_state.current_conv_id == c['id']:
                            st.session_state.messages = []
                            st.session_state.current_conv_id = None
                            st.session_state.current_conv_name = None
                        st.session_state.pending_delete = None
                        st.rerun()
                with c2:
                    if st.button('取消', key=f"cancel_{c['id']}", use_container_width=True):
                        st.session_state.pending_delete = None
                        st.rerun()
            else:
                col1, col2 = st.columns([4, 1])
                with col1:
                    label = f"📄 {c['name']}（{c['msg_count']}条）"
                    if st.button(label, key=f"load_{c['id']}", use_container_width=True):
                        # 加载历史会话到聊天区
                        data = json.loads((DATA_DIR / f"{c['id']}.json").read_text(encoding='utf-8'))
                        st.session_state.messages = data['messages']
                        st.session_state.current_conv_id = c['id']
                        st.session_state.current_conv_name = c['name']
                        st.session_state.pending_delete = None
                        st.rerun()
                with col2:
                    if st.button('🗑️', key=f"delete_{c['id']}", use_container_width=True):
                        st.session_state.pending_delete = c['id']
                        st.rerun()

#展示聊天信息（黑金气泡 + 头像）
for message in st.session_state.messages:
    avatar = '🧑‍💻' if message["role"] == "user" else '👑'
    st.chat_message(message["role"], avatar=avatar).write(message["content"])

#消息输入框
message = st.chat_input("请输入您的问题：")
if message: #字符串会自动转换为布尔值，非空字符串为True，空字符串为False
    st.chat_message('user', avatar='🧑‍💻').write(message)
    print('-----------------》调用AI大模型，请输入:',message)
    #保存用户输入的提示词
    st.session_state.messages.append({"role": "user", "content": message})
    auto_save()  # ① 用户消息发出后立即自动保存

    #调用AI大模型
    client = OpenAI(
        api_key=os.environ.get('DEEPSEEK_API_KEY'),
        base_url="https://api.deepseek.com")

    # ========== 阶段1：带工具调用模型（非流式），让 AI 决定是否需要查库 ==========
    first_response = client.chat.completions.create(
        model="deepseek-chat",
        messages=[
            {"role": "system", "content": system_prompt.replace('{name}', st.session_state.name).replace('{nature}', st.session_state.nature)},
            *st.session_state.messages
        ],
        tools=TOOLS,
        tool_choice="auto",
    )
    first_msg = first_response.choices[0].message

    # ========== 阶段2：执行工具 + 流式输出最终回答 ==========
    if first_msg.tool_calls:
        # AI 要求查库：执行工具
        print('-----------------》AI请求查询数据库')
        tool_messages = []
        for tool_call in first_msg.tool_calls:
            args = json.loads(tool_call.function.arguments)
            sql = args.get("sql", "")
            print('-----------------》执行SQL:', sql)
            result_text = query_database(sql)  # 真正执行 SQL
            tool_messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": result_text,
            })
        # 把工具结果回传给 AI，让它组织最终回答（流式）
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": system_prompt.replace('{name}', st.session_state.name).replace('{nature}', st.session_state.nature)},
                *st.session_state.messages,
                first_msg,
                *tool_messages,
            ],
            stream=True
        )
    else:
        # AI 判断不需要查库，直接流式回答
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": system_prompt.replace('{name}', st.session_state.name).replace('{nature}', st.session_state.nature)},
                *st.session_state.messages,
                first_msg,
            ],
            stream=True
        )

    #输出返回(流式输出)
    full_response='' #相当于一个空笔记本，记录ai的每句话
    with st.chat_message('assistant', avatar='👑'): #with表示接下来的内容都会在这个方法中展示
        response_message = st.empty()  #
        for chunk in response:
            if chunk.choices and chunk.choices[0].delta.content is not None:
                content = chunk.choices[0].delta.content
                full_response += content
                response_message.write(full_response)

    #保存大模型回复的答案
    st.session_state.messages.append({"role": "assistant", "content":full_response})
    auto_save()  # ② AI回复完成后更新自动保存
    st.rerun()   # 刷新页面，让侧边栏立即显示最新会话