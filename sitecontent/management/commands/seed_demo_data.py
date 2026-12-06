import hashlib
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from news.models import Article
from programs.models import Program, FormField
from registrations.models import Registration
from registrations.services import register
from sitecontent.demo_assets import illustration
from sitecontent.demo_content import NEWS, CLASSES, CAMPS, EVENTS
from sitecontent.demo_safety import database_identity, fingerprint, file_path, preflight
from sitecontent.models import DemoDataset, DemoRecord, GalleryImage

KEY = 'marefat-demo-v1'
EXPECTED_RECORDS = 89


class Command(BaseCommand):
    help = 'Seed an explicitly enabled local development database; never modifies existing content.'

    def add_arguments(self, parser):
        parser.add_argument('--clear', action='store_true', help='Interactively remove only verified demo-owned data.')

    def handle(self, *args, **options):
        identity = database_identity()
        if options['clear']:
            return self.clear(identity)
        self.created_files = []
        try:
            with transaction.atomic():
                dataset, _ = DemoDataset.objects.select_for_update().get_or_create(
                    key=KEY, defaults={'database_identity': identity})
                if dataset.database_identity != identity or dataset.state != 'active':
                    raise CommandError('Dataset identity/state mismatch; complete any pending --clear first.')
                if dataset.records.exists():
                    preflight(dataset)
                    if dataset.records.count() != EXPECTED_RECORDS:
                        raise CommandError('Incomplete ownership ledger; refusing automatic repair.')
                    self.stdout.write(self.style.SUCCESS('Demo data already exists and is unchanged. Created: 0.'))
                    return
                self.dataset = dataset
                self.seed()
                dataset.save(update_fields=['files'])
                if dataset.records.count() != EXPECTED_RECORDS:
                    raise CommandError('Unexpected record count; rolling back.')
            self.stdout.write(self.style.SUCCESS('Created: 8 news, 6 classes, 5 camps, 6 events, 15 gallery images, 5 users, 10 registrations, 34 form fields.'))
            self.stdout.write('Demo users have unusable passwords; no external messages or payments were sent.')
        except Exception:
            # Only files created by this invocation, with the exact recorded bytes.
            for path, digest in self.created_files:
                if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
                    path.unlink()
            raise

    def own(self, key, obj):
        # Fingerprint the persisted representation (UTC datetimes/Decimals),
        # not the constructor's equivalent Python values.
        obj.refresh_from_db()
        DemoRecord.objects.create(dataset=self.dataset, key=key, model_label=obj._meta.label_lower,
                                  object_id=str(obj.pk), fingerprint=fingerprint(obj))
        return obj

    def asset(self, key, theme, variant=0):
        name = f'demo/{self.dataset.pk}/{key}.webp'
        path = file_path(self.dataset, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Mosque picture is the existing symbolic asset, copied into owned media.
        data = (Path(settings.BASE_DIR) / 'frontend/static/frontend/mosque-hero.webp').read_bytes() if theme == 'photo' else illustration(theme, variant)
        digest = hashlib.sha256(data).hexdigest()
        with path.open('xb') as output:
            self.created_files.append((path, digest))
            output.write(data)
        self.dataset.files[name] = digest
        return name

    def seed(self):
        now = timezone.now()
        today = timezone.localdate()
        def at(days, hour=17):
            return datetime.combine(today + timedelta(days=days), time(hour), ZoneInfo('Asia/Tehran'))

        for i, (title, summary, theme) in enumerate(NEWS):
            body = f'<p>{summary}</p><p>این خبر آزمایشی برای بررسی قالب سایت کانون معرفت تهیه شده است. هدف این برنامه فراهم‌کردن فرصتی برای یادگیری، همراهی و مشارکت خانواده‌های محله است.</p><h2>همراهی با برنامه‌های کانون</h2><p>جزئیات شرایط حضور و ثبت‌نام از بخش برنامه‌های سایت قابل مشاهده است. این متن اطلاعیه واقعی برگزاری نیست و فقط در محیط توسعه استفاده می‌شود.</p>'
            self.own(f'news-{i}', Article.objects.create(title=title,body=body,cover=self.asset(f'news-{i}', 'photo' if i==1 else theme,i),status='published' if i<6 else 'draft',published_at=now-timedelta(days=i,hours=1)))
        programs = {}
        def program(key, **values):
            obj = self.own(key, Program.objects.create(status='published',registration_open=True,login_required=False,
                registration_starts_at=now-timedelta(days=10), **values))
            self.own(key+'-age', FormField.objects.create(program=obj,key='age',label='سن شرکت‌کننده',kind='integer',required=True))
            self.own(key+'-consent', FormField.objects.create(program=obj,key='consent',label='رضایت همراه یا ولی',kind='boolean',required=obj.kind=='camp',position=1))
            programs[key]=obj
            return obj
        for i,(title,theme,capacity,price,schedule) in enumerate(CLASSES):
            obj = program(f'class-{i}', title=title,kind='class',description=f'دوره آزمایشی {title}؛ آموزش مرحله‌به‌مرحله با تمرین گروهی و همراهی مربی نمونه. این اطلاعات فقط برای بررسی سایت است.',
                instructor=f'مربی نمونه {i+1}',schedule=schedule,venue='کلاس نمونه کانون معرفت',starts_at=at(10+i),
                capacity=capacity,price=price,number_of_sessions=8,age_group='نوجوانان و جوانان',category='آموزش و مهارت',poster=self.asset(f'class-{i}',theme,i))
            if i==3:
                obj.registration_open=False; obj.save(update_fields=['registration_open'])
                self.update_fingerprint(f'class-{i}',obj)
        for i,(title,theme,days,venue,capacity,price) in enumerate(CAMPS):
            obj=program(f'camp-{i}',title=title,kind='camp',description=f'{title}؛ فرصتی برای تجربه مسئولیت‌پذیری و کار گروهی. همراه داشتن کفش مناسب و رضایت ولی در این نمونه فرض شده است. اطلاعات آزمایشی است.',venue=venue,starts_at=at(days,7 if theme!='sky' else 19),capacity=capacity,price=price,age_group='۱۲ تا ۱۸ سال',category='اردو و همراهی',poster=self.asset(f'camp-{i}',theme,i))
            if days<0:
                obj.registration_open=False; obj.save(update_fields=['registration_open']); self.update_fingerprint(f'camp-{i}',obj)
        for i,(title,theme,days,price,venue) in enumerate(EVENTS):
            obj=program(f'event-{i}',title=title,kind='event',description=f'برنامه نمونه «{title}» برای همراهی خانواده‌های محله. این رویداد صرفاً داده آزمایشی محیط توسعه است.',starts_at=at(days,19),venue=venue,capacity=50+i*5,price=price,category='رویدادهای کانون',poster=self.asset(f'event-{i}',theme,i))
            if days<0:
                obj.registration_open=False; obj.save(update_fields=['registration_open']); self.update_fingerprint(f'event-{i}',obj)
        themes=[('مسجد','photo'),('کلاس قرآن','quran'),('اردو','camp'),('مراسم مذهبی','mosque'),('برنامه فرهنگی','books'),('فعالیت نوجوانان','youth'),('رصد آسمان','sky')]
        for i in range(15):
            title,theme=themes[i%len(themes)]
            self.own(f'gallery-{i}',GalleryImage.objects.create(title=f'{title} — تصویر نمونه {i+1}',caption='تصویر نمادین و آزمایشی؛ عکس مستند فعالیت کانون نیست.',image=self.asset(f'gallery-{i}',theme,i),is_published=True,position=i))
        users=[]
        for i in range(5):
            username=f'marefat_demo_{i+1:02d}'
            if get_user_model().objects.filter(username=username).exists():
                raise CommandError('Demo username collision with unowned data; transaction rolled back.')
            users.append(self.own(f'user-{i}',get_user_model().objects.create_user(username=username,password=None,email=f'marefat-demo-{i+1}@example.invalid',first_name='کاربر آزمایشی',last_name=str(i+1),phone_number='00000000000',is_staff=False,is_superuser=False)))
        targets=['class-2','class-2','class-1','class-1','class-0','class-4','camp-0','camp-0','camp-1','camp-4']
        for i,key in enumerate(targets):
            obj=register(user=users[i%5],program_id=programs[key].pk,full_name=f'شرکت‌کننده آزمایشی {i+1}',phone='00000000000',email=f'marefat-demo-{i%5+1}@example.invalid',answers={'age':14+i%4,'consent':True})
            self.own(f'registration-{i}',obj)

    def update_fingerprint(self,key,obj):
        DemoRecord.objects.filter(dataset=self.dataset,key=key).update(fingerprint=fingerprint(obj))

    def clear(self, identity):
        dataset=DemoDataset.objects.filter(key=KEY).first()
        if not dataset:
            self.stdout.write('No owned demo data found.'); return
        if dataset.database_identity!=identity:
            raise CommandError('Dataset identity mismatch.')
        preflight(dataset,clearing=True)
        self.stdout.write(f'Owned records: {dataset.records.count()}; owned files: {len(dataset.files)}.')
        if input(f'Type CLEAR {KEY} to confirm: ').strip()!=f'CLEAR {KEY}':
            raise CommandError('Clear cancelled; no data was deleted.')
        with transaction.atomic():
            dataset=DemoDataset.objects.select_for_update().get(pk=dataset.pk)
            objects=preflight(dataset,clearing=True)
            order=['registrations.registration','programs.formfield','news.article','sitecontent.galleryimage','programs.program','accounts.customuser']
            for label in order:
                for obj in objects:
                    if obj._meta.label_lower==label: obj.delete()
            dataset.records.all().delete()
            dataset.state='clearing'; dataset.save(update_fields=['state'])
        # If a filesystem operation fails, the clearing ledger is retained for
        # a verified retry; no real file or recursive directory is removed.
        for name,digest in dataset.files.items():
            path=file_path(dataset,name)
            if path.exists():
                if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
                    raise CommandError('File changed during clear; ownership ledger retained.')
                path.unlink()
        dataset.delete()
        self.stdout.write(self.style.SUCCESS('Only verified demo-owned records and files were removed.'))
