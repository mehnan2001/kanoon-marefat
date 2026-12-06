from django.db import migrations


def import_courses(apps, schema_editor):
    Course = apps.get_model('courses', 'CourseModel')
    Program = apps.get_model('programs', 'Program')
    alias = schema_editor.connection.alias
    for course in Course.objects.using(alias).select_related('category').iterator():
        program, created = Program.objects.using(alias).get_or_create(
            legacy_course_id=course.pk,
            defaults={
                'title': course.title, 'description': course.description,
                'category': course.category.title if course.category else '',
                'poster': str(course.poster or ''), 'number_of_sessions': course.number_of_sessions,
                'age_group': course.age_group or '', 'price': max(course.price or 0, 0),
                'kind': 'class', 'status': 'published',
                # Existing courses did not have registration forms. Keep enrollment closed.
                'registration_open': False, 'login_required': True,
            },
        )
        if created:
            Program.objects.using(alias).filter(pk=program.pk).update(created_at=course.created_at, updated_at=course.updated_at)


class Migration(migrations.Migration):
    dependencies = [('programs', '0001_initial'), ('courses', '0002_alter_coursemodel_options')]
    operations = [migrations.RunPython(import_courses, migrations.RunPython.noop)]
