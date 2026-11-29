from django.urls import path
from .views import upload_document, list_documents, delete_document, ask_rag_question

urlpatterns = [
    path('upload/', upload_document),
    path('ask/', ask_rag_question, name='documents_rag_ask'),
    path('', list_documents),  # GET /api/documents/
    path('<int:doc_id>/', delete_document),  # DELETE /api/documents/<id>/
]
