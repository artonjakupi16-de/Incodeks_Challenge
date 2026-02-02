from django.urls import path
from .views import TriggerSyncView, TaskListView,TaskDetailView, LastSyncStatusView

urlpatterns = [
    path("sync/", TriggerSyncView.as_view(), name="trigger-sync"),
    path("tasks/", TaskListView.as_view(), name="list-tasks"),
    path("tasks/<int:pk>/", TaskDetailView.as_view(), name="task-detail"),
    path("sync/status/", LastSyncStatusView.as_view(), name="last-sync-status"),
]
