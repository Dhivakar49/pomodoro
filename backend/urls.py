"""
URL configuration for backend project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from backend import views
from documents.views import ask_rag_question

urlpatterns = [
    # Frontend Pages
    path('', views.dashboard_view, name='dashboard'),
    path('tasks/', views.tasks_view, name='tasks'),
    path('uploads/', views.uploads_view, name='uploads'),
    path('analytics/', views.analytics_view, name='analytics'),
    
    # Admin
    path('admin/', admin.site.urls),
    
    # API Endpoints
    path('api/pomodoro/', include('pomodoro.urls')),
    path('api/tasks/', include('tasks.urls')),
    path('api/documents/', include('documents.urls')),
    path('api/rag/ask/', ask_rag_question, name='rag_ask'),
    path('api/analytics/', include('analytics.urls')),
]

# Serve media files in development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
