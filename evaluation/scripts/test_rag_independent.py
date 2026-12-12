import re
from unittest.mock import MagicMock, AsyncMock, patch
import pytest
from langchain_core.runnables import RunnableLambda
from rag_service.generation.rag_chain import RAGChain
from rag_service.retrieval.hybrid_retriever import HybridSearchResult
from backend.app.services.rag_client import RAGServiceClient

@pytest.fixture
def chunks():
    return [HybridSearchResult(id='c1', score=0.9, content='Returns are accepted within 30 days.', metadata={'source':'policy.pdf'})]

def chain(output):
    def respond(_):
        if isinstance(output, Exception):
            raise output
        return output
    return RAGChain(retriever=MagicMock(), llm=RunnableLambda(respond), structured=False)

def test_empty_retrieval_abstains():
    result = chain(RuntimeError('LLM must not be called')).summarize_retrieved('What is the policy?', [])
    assert 'couldn\'t find relevant information' in result.lower()

def test_valid_citation(chunks):
    answer = 'Returns are accepted within 30 days. [policy.pdf#c1]'
    assert chain(answer).summarize_retrieved('Return period?', chunks) == answer

def test_fabricated_citation_rejected(chunks):
    result = chain('Returns are accepted within 30 days. [fake.pdf#c99]').summarize_retrieved('Return period?', chunks)
    assert 'fake.pdf#c99' not in result

def test_missing_citation_rejected(chunks):
    result = chain('Returns are accepted within 30 days.').summarize_retrieved('Return period?', chunks)
    assert '[policy.pdf#c1]' in result or 'cannot' in result.lower() or 'couldn\'t' in result.lower()

def test_unsupported_claim_rejected(chunks):
    result = chain('Returns are accepted within 90 days. [policy.pdf#c1]').summarize_retrieved('Return period?', chunks)
    assert '90 days' not in result

def test_empty_summary_not_accepted(chunks):
    assert chain('   ').summarize_retrieved('Return period?', chunks).strip()

def test_mock_cites_actual_chunk(chunks):
    result = RAGChain(retriever=MagicMock(), structured=False, mock_mode=True).summarize_retrieved('Return period?', chunks)
    assert '[policy.pdf#c1]' in result and '30 days' in result

def test_mock_unanswerable_question_abstains(chunks):
    result = RAGChain(retriever=MagicMock(), structured=False, mock_mode=True).summarize_retrieved('Who is the CEO?', chunks)
    assert any(x in result.lower() for x in ('couldn\'t find','not provided','not available','cannot answer','insufficient'))

def test_provider_failure_has_fallback(chunks):
    result = chain(RuntimeError('Simulated provider failure')).summarize_retrieved('Return period?', chunks)
    assert isinstance(result,str) and result.strip()

@pytest.mark.asyncio
async def test_backend_preserves_existing_chunks_contract():
    response = MagicMock(status_code=200)
    chunks = [{'id':'c1','content':'Returns within 30 days.'}]
    response.json.return_value = {'chunks':chunks,'summary':'Returns within 30 days. [policy.pdf#c1]'}
    with patch('httpx.AsyncClient.post', new_callable=AsyncMock, return_value=response):
        result = await RAGServiceClient(base_url='http://localhost:8001',internal_secret='test').retrieve_relevant_information('Return period?', 'test-session')
    assert result == chunks
