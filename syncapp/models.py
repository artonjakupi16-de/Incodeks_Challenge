from django.db import models
#formyselfmakesure

class Task(models.Model):
    external_id = models.CharField(max_length=64, unique=True, db_index=True)
    title = models.CharField(max_length=255)
    status = models.CharField(max_length=32)  
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.external_id}: {self.title}"


class SyncRun(models.Model):
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=32, default="unknown")  
    message = models.TextField(blank=True, default="")
    error_type = models.CharField(max_length=128, blank=True, default="")

    total_tasks = models.PositiveIntegerField(default=0)
    created_tasks = models.PositiveIntegerField(default=0)
    updated_tasks = models.PositiveIntegerField(default=0)
    attempts = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"SyncRun({self.id}) {self.status}"
