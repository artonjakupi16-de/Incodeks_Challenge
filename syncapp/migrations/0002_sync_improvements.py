from django.db import migrations, models
import django.db.models.deletion


def dedupe_tasks(apps, schema_editor):
    Task = apps.get_model("syncapp", "Task")
    seen = set()

    # Keep newest per external_id 
    for task in Task.objects.order_by("-updated_at", "-id").only("id", "external_id"):
        if task.external_id in seen:
            Task.objects.filter(id=task.id).delete()
        else:
            seen.add(task.external_id)


class Migration(migrations.Migration):
    dependencies = [
        ("syncapp", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(dedupe_tasks, reverse_code=migrations.RunPython.noop),

        migrations.AlterField(
            model_name="task",
            name="external_id",
            field=models.CharField(db_index=True, max_length=64, unique=True),
        ),
        migrations.AlterField(
            model_name="task",
            name="status",
            field=models.CharField(
                choices=[("todo", "To do"), ("in_progress", "In progress"), ("done", "Done")],
                max_length=32,
            ),
        ),
        migrations.AddField(
            model_name="syncrun",
            name="error_type",
            field=models.CharField(blank=True, default="", max_length=128),
        ),
        migrations.AddField(
            model_name="syncrun",
            name="total_tasks",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="syncrun",
            name="created_tasks",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="syncrun",
            name="updated_tasks",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="syncrun",
            name="retry_of",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="retries",
                to="syncapp.syncrun",
            ),
        ),
        migrations.AlterField(
            model_name="syncrun",
            name="status",
            field=models.CharField(
                choices=[("running", "Running"), ("success", "Success"), ("failed", "Failed")],
                default="running",
                max_length=32,
            ),
        ),
    ]
