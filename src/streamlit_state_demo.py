import streamlit as st

if 'stage' not in st.session_state:
    st.session_state['stage'] = 'input'
if st.session_state['stage'] == 'input':
    st.write("请输入合同信息")
    if st.button('下一步'):
        st.session_state['stage'] = 'editing'
        st.rerun()
elif st.session_state['stage'] == 'editing':
    st.text('合同内容：xxxxx')
    if st.button('返回'):
        st.session_state['stage'] = 'ending'
        st.rerun()