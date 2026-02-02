from django.db import migrations, models

#formyselfmakesure
class Migration(migrations.Migration):
    dependencies = [
        ("syncapp", "0002_sync_improvements"),
    ]

    operations = [
        migrations.AddField(
            model_name="syncrun",
            name="attempts",
            field=models.PositiveIntegerField(default=0),
        ),
    ]
