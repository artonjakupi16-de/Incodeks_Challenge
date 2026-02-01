from django.views.generic import TemplateView
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from .services import sync_tasks
from .models import Task, SyncRun
from .serializers import TaskSerializer, SyncRunSerializer


class DashboardView(TemplateView):
    template_name = "syncapp/dashboard.html"


class TriggerSyncView(APIView):
    def post(self, request):
        run = sync_tasks()
        data = SyncRunSerializer(run).data

    
        if run.status == "failed":
            return Response({"ok": False, "run": data}, status=status.HTTP_502_BAD_GATEWAY)

        return Response({"ok": True, "run": data}, status=status.HTTP_200_OK)


class TaskListView(APIView):
    def get(self, request):
        qs = Task.objects.all().order_by("-updated_at")
        return Response(TaskSerializer(qs, many=True).data, status=status.HTTP_200_OK)


class LastSyncStatusView(APIView):
    def get(self, request):
        last = SyncRun.objects.order_by("-started_at").first()
        if not last:
            return Response({"status": "no sync yet"}, status=status.HTTP_200_OK)
        return Response(SyncRunSerializer(last).data, status=status.HTTP_200_OK)
