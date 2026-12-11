from src.fusion import rrf_fusion
from src.loader import SnapshotDocuments, assert_external_api_allowed
from src.query_processing import rewrite_query
from src.retrieval import bm25_search, faiss_search


PARENT_CONTEXT_CHAR_BUDGET = 4000


def build_context(rrf_results, top_k=3, *, parent_contents=None, parent_char_budget=PARENT_CONTEXT_CHAR_BUDGET):
    context_parts = []
    top_doc = rrf_results[:top_k]
    rendered = {item["document"].page_content for item in top_doc}
    used_parent_chars = 0
    for item in top_doc:
        doc = item['document']
        chunk_id = doc.metadata.get('chunk_id','未知chunk')
        source = doc.metadata.get("source") or doc.metadata.get("source_file")
        citation = f"{source}|{chunk_id}" if source else chunk_id
        content = doc.page_content
        context_parts.append(
            f'来源：{citation}\n内容：{content}'
        )
        if parent_contents:
            parent = parent_contents.get(doc.metadata.get("parent_id"))
            if parent and parent not in rendered:
                supplemental = f"父块上下文（补充来源：{citation}）\n{parent}"
                if used_parent_chars + len(supplemental) <= parent_char_budget:
                    context_parts.append(supplemental)
                    rendered.add(parent)
                    used_parent_chars += len(supplemental)
    context = '\n\n----------\n\n'.join(context_parts)
    return context
def generate_answer(query, context, llm):

    prompt = f"""
    你是一名工业污水处理业务助手。

    请严格依据以下参考资料回答用户问题。
    如果参考资料不足以回答，请明确说明，不要编造。
    回答时引用对应的来源编号（chunk_id）。

    参考资料：
    {context}

    用户问题：
    {query}
    """
    response = llm.invoke(prompt)
    return response.content
def rag_answer(llm,query,vectorestore,bm25,documents):
    canonical = isinstance(documents, SnapshotDocuments)
    if canonical:
        assert_external_api_allowed()
        documents.assert_current()
    rewritten_query = rewrite_query(query,llm)
    if canonical:
        documents.assert_current()
    faiss_result=faiss_search(rewritten_query,vectorstore=vectorestore,k=5)
    bm25_result = bm25_search(rewritten_query,bm25,documents,k=10)
    rrf_result = rrf_fusion(bm25_result,faiss_result,top_k=10)
    context = build_context(
        rrf_result, top_k=5, parent_contents=documents.parent_contents if canonical else None
    )
    if canonical:
        documents.assert_current()
    answer = generate_answer(query,context,llm)
    return answer

