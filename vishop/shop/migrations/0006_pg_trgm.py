from django.db import migrations


def enable_pg_trgm(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    schema_editor.execute(
        "CREATE INDEX IF NOT EXISTS shop_artist_name_trgm "
        "ON shop_artist USING gin (name gin_trgm_ops)"
    )
    schema_editor.execute(
        "CREATE INDEX IF NOT EXISTS shop_release_title_trgm "
        "ON shop_release USING gin (title gin_trgm_ops)"
    )


def disable_pg_trgm(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute("DROP INDEX IF EXISTS shop_artist_name_trgm")
    schema_editor.execute("DROP INDEX IF EXISTS shop_release_title_trgm")


class Migration(migrations.Migration):
    dependencies = [
        ("shop", "0005_store_sync_cursor"),
    ]

    operations = [
        migrations.RunPython(enable_pg_trgm, disable_pg_trgm),
    ]
