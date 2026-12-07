import streamlit as st
import requests
import base64

from aiohttp import payload

from notebooks.contract_generator_study import key

from streamlit_state_demo import key_confirmed, draft_data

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
BASE_URL = "http://127.0.0.1:8000"
def call_api(request_data,url):
    try:
        response = requests.post(
            url=url,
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

st.title('工业污水智能业务助手')
mode = st.radio('请选择功能',['知识库问答','智能报价','合同审查'],horizontal=True)
if mode == '合同审查':
    uploaded_file = st.file_uploader(
        '上传待审查的合同',
        type=['docx']
    )
    if st.button('开始审查'):
        if uploaded_file is None:
            st.warning('请先上传docx合同')
        else:
            try:
                with st.spinner('正在审查合同中....'):
                    response = requests.post(
                        "http://127.0.0.1:8000/contract-review",
                        files={'file': (
                            uploaded_file.name,
                            uploaded_file.getvalue(),
                            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

                        )},
                        timeout=600
                    )
                response.raise_for_status()
                data = response.json()
                st.success(f'审查完成，共{data["total"]}项')
                for result in data["results"]:
                    st.subheader(
                        f"{result['rule_id']}：{result['status']}"
                    )
                    st.write("合同原文：", result["evidence"])
                    st.write("存在问题：", result["issue"])
                    st.write("修改建议：", result["suggestion"])
                    report_data = base64.b64decode(data['report_base64'])
                st.download_button(
                        label = "下载Word审查报告",
                        data = report_data,
                        file_name="合同审查报告.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    )
            except requests.exceptions.RequestException as e:
                st.error(f'合同审查失败：{e}')

def render_rag():
    url = f'{BASE_URL}/agent'
    st.subheader('知识库问答')
    question = st.text_input('请输出问题')
    if st.button('提交问题'):
        if not question.strip():
            st.warning('请输入内容')
        else:
            request_data = {
                'business_type':'rag',
                 'payload':{'question':question}
            }
            with st.spinner('正在处理问题'):
                data = call_api(request_data,url)
            st.markdown(data['answer'])
def render_price():
    url = f'{BASE_URL}/agent'
    st.subheader('智能报价助手')
    question = st.text_area('请输入污水报价需求')
    if st.button('开始报价'):
        if not question.strip():
            st.warning('请输入报价需求')
        else:
            request_data = {
                'business_type':'pricing',
                'payload':{'question':question}
            }
            with st.spinner('正在处理问题'):
                data = call_api(request_data,url)
            st.markdown(data['answer'])
def render_contract():
    url = f'{BASE_URL}/agent'
    st.subheader('合同生成助手')
    if 'stage' not in st.session_state:
        st.session_state['stage'] = 'input'
    if st.session_state['stage'] == 'input':
        st.subheader('第一步，请输入合同内容')
        user_input = st.text_area('清输入合同内容'key="contract_user_input",
        placeholder="例如：北京测试有限公司，罐车运输，25元每吨，含税，每月结算一次。")
        if st.button('提取合同内容',key="extract_contract"):
            if not user_input.strip():
                st.error('请输入合同具体需求')
                st.stop()
            request_data = {
                'business_type':'contract',
                'payload':{
                    'action':'extract_contract',
                    'user_input':user_input,
                }
            }
            with st.spinner('正在提取合同信息：'):
                data= call_api(request_data,url)
            if data.get('status') = 'extracted':
                st.session_state['drafted_data'] = data['drafted_data']
            st.session_state.pop('confirmed',None)
            st.session_state.pop('params',None)
            st.session_state['stage'] = 'editing'
            st.rerun()
    elif st.session_state['stage'] == 'editing':
        confirmed = {}
         st.subheader('补充并确认合同参数')
         drafted_data = st.session_state['drafted_data']
         form_data = drafted_data.copy()
         form_data.update(st.session_state.get('confirmed',{}))
         with st.form('contract_form'):
             for key, label in CONTRACT_FIELDS.items():
                 row_data = form_data.get(key)
                 key_confirmed = st.text_area(
                     label = label,
                     value = row_data if row_data else "",
                     key = f'confirmed_{key}',
                 )
                confirmed[key] = key_confirmed
         submitted = st.form_submit_button('提交申请')
         if submitted:
             st.session_state['confirmed'] = confirmed
             request_data = {
                 'business_type':'contract',
                 payload={
                 "actioin" = "check"
                 "draft_data":drafted_data,
                 "confirmed":confirmed,
             }
             }
         with st.spinner('正在检查合同参数'):
             response_data = call_api(request_data,url)
         if response_data['status'] == 'need_info':
             missing = response_data.get('missing',[])
             st.warning('合同信息不全，请补充信息')
             for key in missing:
                 st.write(f'- {CONTRACT_FIELDS.get(key, key)}')
         elif response_data['status'] == 'confirmation_required':
             st.session_state['params'] = response_data['params']
             st.session_state['stage'] = 'confirming'
             st.rerun()
    elif st.session_state['stage'] == 'confirming':
         st.subheader('第三部，核实合同信息')
         st.info("请核实以下合同参数。确认无误后，系统将生成 Word 合同。")
         st.json(st.session_state['params'])
         co1,co2 = st.columns(2)
         with co1:
             st.button('确认参数正确',key='confirm_contract')
             st.session_state['stage'] = 'generate'
             st.rerun()
         with co2:
             st.button('需要重新核实参数',key='re-editing_contract')
             st.session_state['stage'] = 'editing'
             st.rerun()
    elif st.session_state['stage'] == 'generate':
         st.subheader('第四部，生成合同')
         request_data = {
             'business_type':'contract',
             'payload':{
                 'action':'generate',
                 'params':st.session_state.get('params')
             }
         }
         with st.spinner('正在生成合同'):
             data = call_api(request_data,url)
             


