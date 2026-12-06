from news.models import Article
from programs.models import Program
from registrations.models import Registration
from payments.models import Payment

article_status_choices = Article.Status.choices
program_status_choices = Program.Status.choices
registration_status_choices = Registration.Status.choices
payment_status_choices = Payment.Status.choices
