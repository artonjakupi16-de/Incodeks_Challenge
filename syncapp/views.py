from django.views.generic import TemplateView
from django.db.models import Q
from django.utils.dateparse import parse_datetime
from django.shortcuts import get_object_or_404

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
        try:
            run = sync_tasks()
        except Exception as exc:
            # Defensive: we still return JSON, never an HTML 500 page.
            return Response(
                {"ok": False, "error": str(exc)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        payload = {"ok": run.status == "success", "run": SyncRunSerializer(run).data}

        if run.status == "failed":
            return Response(payload, status=status.HTTP_502_BAD_GATEWAY)

        return Response(payload, status=status.HTTP_200_OK)


class TaskListView(APIView):
    DEFAULT_LIMIT = 200
    MAX_LIMIT = 500
    ALLOWED_ORDER = {"updated_at", "-updated_at"}

    def get(self, request):
        qs = Task.objects.all()

        status_param = request.query_params.get("status")
        if status_param:
            qs = qs.filter(status=status_param)

        external_id = request.query_params.get("external_id")
        if external_id:
            qs = qs.filter(external_id=external_id)

        q = request.query_params.get("q")
        if q:
            qs = qs.filter(Q(external_id__icontains=q) | Q(title__icontains=q))

        updated_after = request.query_params.get("updated_after")
        if updated_after:
            dt = parse_datetime(updated_after)
            if dt is None:
                return Response(
                    {"error": "Invalid updated_after datetime. Use ISO format, e.g. 2026-02-01T18:34:33Z"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            qs = qs.filter(updated_at__gte=dt)

        updated_before = request.query_params.get("updated_before")
        if updated_before:
            dt = parse_datetime(updated_before)
            if dt is None:
                return Response(
                    {"error": "Invalid updated_before datetime. Use ISO format, e.g. 2026-02-01T18:34:33Z"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            qs = qs.filter(updated_at__lte=dt)

        order = request.query_params.get("order", "-updated_at")
        if order not in self.ALLOWED_ORDER:
            return Response(
                {"error": f"Invalid order. Allowed: {sorted(self.ALLOWED_ORDER)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        qs = qs.order_by(order)

        limit_raw = request.query_params.get("limit")
        if limit_raw:
            try:
                limit = int(limit_raw)
            except ValueError:
                return Response({"error": "limit must be an integer"}, status=status.HTTP_400_BAD_REQUEST)
        else:
            limit = self.DEFAULT_LIMIT

        limit = max(1, min(limit, self.MAX_LIMIT))
        qs = qs[:limit]

        return Response(TaskSerializer(qs, many=True).data, status=status.HTTP_200_OK)


class TaskDetailView(APIView):
    def delete(self, request, pk: int):
        task = get_object_or_404(Task, pk=pk)
        task.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    
    
class LastSyncStatusView(APIView):
    def get(self, request):
        from .models import SyncRun

        last = SyncRun.objects.order_by("-started_at").first()
        if not last:
            return Response({"status": "no sync yet"}, status=status.HTTP_200_OK)
        return Response(SyncRunSerializer(last).data, status=status.HTTP_200_OK)
