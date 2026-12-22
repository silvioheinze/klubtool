from django.urls import path
from . import views

app_name = 'inquiry'

urlpatterns = [
    # Inquiry CRUD URLs
    path('', views.InquiryListView.as_view(), name='inquiry-list'),
    path('create/', views.InquiryCreateView.as_view(), name='inquiry-create'),
    path('<int:pk>/', views.InquiryDetailView.as_view(), name='inquiry-detail'),
    path('<int:pk>/text-version/', views.inquiry_text_version_save_view, name='inquiry-text-version-save'),
    path('<int:pk>/edit/', views.InquiryUpdateView.as_view(), name='inquiry-edit'),
    path('<int:pk>/delete/', views.InquiryDeleteView.as_view(), name='inquiry-delete'),
    path('<int:pk>/export-pdf/', views.InquiryExportPDFView.as_view(), name='inquiry-export-pdf'),
    path('<int:pk>/attach/', views.inquiry_attachment_view, name='inquiry-attach'),
    path('<int:inquiry_pk>/attachments/<int:pk>/delete/', views.inquiry_attachment_delete_view, name='inquiry-attachment-delete'),
    path('<int:inquiry_pk>/attachments/<int:pk>/download/', views.inquiry_attachment_download_view, name='inquiry-attachment-download'),
    path('<int:inquiry_pk>/answer-files/<int:pk>/download/', views.inquiry_answer_file_download_view, name='inquiry-answer-file-download'),
    path('<int:pk>/status-change/', views.inquiry_status_change_view, name='inquiry-status-change'),
    path('<int:inquiry_pk>/status/<int:status_pk>/delete/', views.inquiry_status_delete_view, name='inquiry-status-delete'),
    path('<int:pk>/intervention/add/', views.inquiry_intervention_add_view, name='inquiry-intervention-add'),
    path('<int:pk>/intervention/delete/', views.inquiry_intervention_delete_view, name='inquiry-intervention-delete'),
]
