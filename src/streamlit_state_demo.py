import streamlit as st
import requests
from urllib.parse import quote


# ============================================================
# 1. API 地址
# ============================================================

BASE_URL = "http://127.0.0.1:8000"
API_URL = f"{BASE_URL}/agent"
DOWNLOAD_URL = f"{BASE_URL}/download"


# ============================================================
# 2. 合同字段配置
# ============================================================

CONTRACT_FIELDS = {
    "company_name": "甲方公司名称",
    "company_credit_code": "统一社会信用代码",
    "registered_address": "注册地址",
    "source_address": "污水来源地址",

    "contract_start": "合同开始日期",
    "contract_end": "合同结束日期",
    "wastewater_name": "污水名称",
    "unit_price": "污水处理单价（元/吨）",

    "tax_basis": "计税方式（含税/不含税）",
    "tax_rate": "税率",
    "reconciliation_day": "对账日期",
    "settlement_cycle": "结算周期",
    "payment_days": "付款期限（天）",

    "client_contact_name": "客户联系人",
    "client_contact_phone": "客户联系电话",

    "wq_codcr": "CODcr（mg/L）",
    "wq_cods": "CODs（mg/L）",
    "wq_bod5": "BOD5（mg/L）",
    "wq_ss": "悬浮物SS（mg/L）",
    "wq_nh4_n": "氨氮NH4-N（mg/L）",
    "wq_tn": "总氮TN（mg/L）",
    "wq_tp": "总磷TP（mg/L）",
    "wq_oil": "石油类（mg/L）",
    "wq_tds": "溶解性总固体TDS（mg/L）",
    "wq_ph": "pH值",
}


# ============================================================
# 3. 通用函数
# ============================================================

def reset_contract():
    """清理当前合同流程的数据，准备创建一份新合同。"""

    keys = [
        "draft_data",
        "confirmed",
        "params",
        "file_name",
        "file_data",
    ]

    for item in keys:
        st.session_state.pop(item, None)

    # 清理动态表单控件的状态，避免新合同沿用上一份合同的输入值
    for key in CONTRACT_FIELDS:
        st.session_state.pop(f"contract_{key}", None)

    st.session_state.pop("contract_user_input", None)
    st.session_state["stage"] = "input"


def call_api(request_data):
    """调用统一 /agent 接口，并返回后端 JSON 数据。"""

    try:
        response = requests.post(
            url=API_URL,
            json=request_data,
            timeout=100,
        )

    except requests.exceptions.ConnectionError:
        st.error("无法连接后端服务，请检查 FastAPI 是否已经启动。")
        st.stop()

    except requests.exceptions.Timeout:
        st.error("请求超时，请稍后重试。")
        st.stop()

    except requests.exceptions.RequestException as e:
        st.error(f"HTTP 请求发生异常：{e}")
        st.stop()

    if response.status_code != 200:
        st.error(
            f"请求失败，HTTP 状态码：{response.status_code}\n\n"
            f"后端返回：{response.text}"
        )
        st.stop()

    try:
        response_data = response.json()
    except ValueError:
        st.error("后端返回的数据不是有效的 JSON。")
        st.stop()

    return response_data


def download_contract(file_name):
    """通过后端下载接口获取 Word 文件的二进制数据。"""

    # 将文件名作为 URL 路径参数传递，避免中文文件名造成 URL 编码问题
    safe_file_name = quote(file_name, safe="")
    download_url = f"{DOWNLOAD_URL}/{safe_file_name}"

    try:
        # 这里按 GET 下载接口编写。
        # 如果后端实际使用 @app.post('/download/{file_name}')，
        # 请将 requests.get 改为 requests.post。
        response = requests.get(
            url=download_url,
            timeout=100,
        )

    except requests.exceptions.ConnectionError:
        st.error("无法连接后端下载服务，请检查 FastAPI 是否已经启动。")
        st.stop()

    except requests.exceptions.Timeout:
        st.error("合同文件下载超时，请稍后重试。")
        st.stop()

    except requests.exceptions.RequestException as e:
        st.error(f"下载请求发生异常：{e}")
        st.stop()

    if response.status_code != 200:
        st.error(
            f"下载失败，HTTP 状态码：{response.status_code}\n\n"
            f"后端返回：{response.text}"
        )
        st.stop()

    return response.content


# ============================================================
# 4. 初始化页面状态
# ============================================================

if "stage" not in st.session_state:
    st.session_state["stage"] = "input"


st.title("工业污水合同助手")


# ============================================================
# 5. 第一阶段：输入自然语言并提取合同信息
# ============================================================

if st.session_state["stage"] == "input":

    st.subheader("第一步：输入合同需求")

    user_input = st.text_area(
        "请输入合同需求",
        key="contract_user_input",
        placeholder="例如：北京测试有限公司，罐车运输，25元每吨，含税，每月结算一次。",
    )

    if st.button("提取合同信息", key="extract_contract"):

        if not user_input.strip():
            st.warning("请先输入合同需求。")
            st.stop()

        request_data = {
            "business_type": "contract",
            "payload": {
                "action": "extract",
                "user_input": user_input,
            },
        }

        with st.spinner("正在提取合同信息..."):
            response_data = call_api(request_data)

        if response_data.get("status") == "extracted":
            st.session_state["draft_data"] = response_data["draft_data"]

            # 新一轮提取时，清除可能存在的旧确认数据
            st.session_state.pop("confirmed", None)
            st.session_state.pop("params", None)

            st.session_state["stage"] = "editing"
            st.rerun()

        else:
            st.error(f"合同信息提取未成功：{response_data}")


# ============================================================
# 6. 第二阶段：补充合同参数并提交检查
# ============================================================

elif st.session_state["stage"] == "editing":

    st.subheader("第二步：补充并检查合同参数")

    draft_data = st.session_state.get("draft_data", {})

    # 首次进入时使用大模型提取结果；
    # 从确认页面返回时，使用用户上一次提交的内容覆盖原始提取结果。
    form_data = draft_data.copy()
    form_data.update(st.session_state.get("confirmed", {}))

    confirmed = {}

    with st.form("contract_form"):

        for key, label in CONTRACT_FIELDS.items():

            raw_data = form_data.get(key)

            key_confirmed = st.text_input(
                label,
                value="" if raw_data is None else str(raw_data),
                key=f"contract_{key}",
            )

            confirmed[key] = key_confirmed

        submitted = st.form_submit_button("提交检查")

    if submitted:

        st.session_state["confirmed"] = confirmed

        request_data = {
            "business_type": "contract",
            "payload": {
                "action": "check",
                "draft_data": draft_data,
                "confirmed": confirmed,
            },
        }

        with st.spinner("正在检查合同参数..."):
            response_data = call_api(request_data)

        if response_data.get("status") == "need_info":

            missing = response_data.get("missing", [])

            st.warning("合同参数尚不完整，请补充以下信息：")

            for key in missing:
                st.write(f"- {CONTRACT_FIELDS.get(key, key)}")

            # 保持在 editing 阶段，用户补齐后再次提交即可。

        elif response_data.get("status") == "confirmation_required":

            st.session_state["params"] = response_data["params"]
            st.session_state["stage"] = "confirming"
            st.rerun()

        else:
            st.error(f"合同参数检查返回了未预期的结果：{response_data}")


# ============================================================
# 7. 第三阶段：人工最终确认
# ============================================================

elif st.session_state["stage"] == "confirming":

    st.subheader("第三步：最终确认合同参数")

    st.info("请核实以下合同参数。确认无误后，系统将生成 Word 合同。")

    st.json(st.session_state["params"])

    col1, col2 = st.columns(2)

    with col1:
        if st.button("确认参数正确", key="confirm_contract"):
            st.session_state["stage"] = "generate"
            st.rerun()

    with col2:
        if st.button("需要修改", key="edit_contract_again"):
            st.session_state["stage"] = "editing"
            st.rerun()


# ============================================================
# 8. 第四阶段：调用后端生成合同
# ============================================================

elif st.session_state["stage"] == "generate":

    st.subheader("第四步：生成合同")

    request_data = {
        "business_type": "contract",
        "payload": {
            "action": "generate",
            "params": st.session_state["params"],
        },
    }

    with st.spinner("正在生成 Word 合同..."):
        response_data = call_api(request_data)

    if response_data.get("status") == "generated":

        st.session_state["file_name"] = response_data["file_name"]

        # 清除可能存在的旧文件缓存
        st.session_state.pop("file_data", None)

        st.session_state["stage"] = "complete"
        st.rerun()

    elif response_data.get("status") == "need_info":

        st.warning("生成前检查发现参数缺失，请返回补充。")
        st.write(response_data.get("missing", []))

        st.session_state["confirmed"] = st.session_state["params"]
        st.session_state["stage"] = "editing"
        st.rerun()

    else:
        st.error(f"合同生成未成功：{response_data}")


# ============================================================
# 9. 第五阶段：下载合同
# ============================================================

elif st.session_state["stage"] == "complete":

    st.success("合同生成成功！")

    file_name = st.session_state["file_name"]
    st.write(f"文件名称：{file_name}")

    # 文件只下载一次并保存在 Session State 中，
    # 避免页面重新运行时重复向后端请求文件。
    if "file_data" not in st.session_state:

        with st.spinner("正在获取合同文件..."):
            st.session_state["file_data"] = download_contract(file_name)

    st.download_button(
        label="下载合同",
        data=st.session_state["file_data"],
        file_name=file_name,
        mime=(
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document"
        ),
        key="download_contract_file",
    )

    if st.button("重新生成合同", key="new_contract"):
        reset_contract()
        st.rerun()
