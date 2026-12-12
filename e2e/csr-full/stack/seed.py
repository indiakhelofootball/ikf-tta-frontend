# Seed for the CSR end-to-end run. Piped into `manage.py shell` on a FRESH
# SQLite file (see harness/stack.py). Prints one SEED_JSON= line the runner reads.
#
# TTA base records (config lists, trials, vendor, payments) are created
# directly; CSR records that carry rules (closing a grant, funder logins) go
# through the real API so the seed obeys the same checks staff do.

import json
import datetime
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from config.models import ConfigOption
from csr.models import (
    CSRActivity, CSRActivityType, CSRDeliverable, CSRExpenseTag, CSRProject,
    CSRReport, CSRWorkOrder,
)
from payments.models import PaymentRequest
from permissions.models import UserModulePermission
from test_support.factories import create_vendor, create_work_order
from trials.models import Trial, TrialCity

User = get_user_model()
PW = 'E2e-Pass-2026'
TODAY = datetime.date.today()


def opt(category, value, active=True):
    o, _ = ConfigOption.objects.get_or_create(category=category, value=value)
    if o.is_active != active:
        o.is_active = active
        o.save()
    return o


def user(key, role, grants=(), first='E2E', last=None):
    email = f'{key}@e2e.test'
    u = User.objects.create_user(email=email, password=PW, role=role,
                                 first_name=first, last_name=last or key.title())
    for module, edit in grants:
        UserModulePermission.objects.create(user=u, module=module, can_view=True, can_edit=edit)
    return {'email': email, 'password': PW, 'id': u.id, 'role': role}


# D-045 (12 Dec 2026): CSR has one kind of user. `csr_certificate` left the
# registry, so `finance` is a CSR editor like `editor` (kept as its own login
# because cases read the key), and `cert_only` holds only a leftover
# csr_certificate row, which gates nothing: it is a user with no CSR grant.
# D-046: `admin_nocsr` (ADMIN, no csr row) has csr view from its role.
users = {
    'super': user('super', 'SUPER_ADMIN'),
    'admin': user('admin', 'ADMIN', [('csr', True)]),
    'editor': user('editor', 'CSR_OPS', [('csr', True)]),
    'viewer': user('viewer', 'CSR_OPS', [('csr', False)]),
    'finance': user('finance', 'CSR_OPS', [('csr', True)]),
    'editor_tta': user('editortta', 'REP', [('csr', True), ('trials', False)]),
    'tta_only': user('ttaonly', 'REP', [('vendors', False)]),
    'cert_only': user('certonly', 'CSR_OPS', [('csr_certificate', True)]),
    'admin_nocsr': user('adminnocsr', 'ADMIN'),
    'trials_viewer': user('trialsviewer', 'REP', [('trials', False)]),
    'disabled': user('disabled', 'CSR_OPS', [('csr', True)]),
}
User.objects.filter(email=users['disabled']['email']).update(is_active=False)

# Admin lists
ttp = opt('project_name', 'E2E Trials Project')
csr_proj = opt('project_name', 'E2E CSR Projects')
for s in ('Season 5', 'Season 6'):
    opt('season', s)
alpha = opt('csr_funder', 'Alpha Steel Limited')
beta = opt('csr_funder', 'Beta Capital')
vn_one = opt('vendor_name', 'Kickstart Life Skills')
vn_two = opt('vendor_name', 'Goal Academy Partners')
vn_free = opt('vendor_name', 'Unlinked Coaching Collective')
pc_life = opt('partner_category', 'Life Skill Development')
prog = opt('training_programme', 'Football Player Development')
prog2 = opt('training_programme', 'Nutrition Awareness Workshop')
for st in ('Vendor', 'Contractor'):
    opt('service_type', st)

t_trial = CSRActivityType.objects.create(name='Trial', is_master=True)
t_workshop = CSRActivityType.objects.create(name='Workshop')
t_training = CSRActivityType.objects.create(name='Training')
t_unused = CSRActivityType.objects.create(name='Unused Type')

# TTA trials and cities (project + season = what a grant may fund)
trial_a = Trial.objects.create(trial_name='E2E Trial Jaipur', trial_code='E2E-TRL-001',
                               season='Season 5', trial_type=ttp.value)
trial_b = Trial.objects.create(trial_name='E2E Trial Udaipur', trial_code='E2E-TRL-002',
                               season='Season 5', trial_type=ttp.value)
trial_other = Trial.objects.create(trial_name='E2E Trial Other Season', trial_code='E2E-TRL-009',
                                   season='Season 6', trial_type=ttp.value)
c_jaipur = TrialCity.objects.create(trial=trial_a, city_code='E2E-C-001', city_name='Jaipur',
                                    state='Rajasthan', assigned_by='e2e')
c_ajmer = TrialCity.objects.create(trial=trial_a, city_code='E2E-C-002', city_name='Ajmer',
                                   state='Rajasthan', assigned_by='e2e')
c_udaipur = TrialCity.objects.create(trial=trial_b, city_code='E2E-C-003', city_name='Udaipur',
                                     state='Rajasthan', assigned_by='e2e')
c_spare = TrialCity.objects.create(trial=trial_b, city_code='E2E-C-004', city_name='Kota',
                                   state='Rajasthan', assigned_by='e2e')
c_other = TrialCity.objects.create(trial=trial_other, city_code='E2E-C-009', city_name='Bikaner',
                                   state='Rajasthan', assigned_by='e2e')

# TTA money: one vendor, one work order, paid and unpaid payments to tag
vendor = create_vendor(vendor_name=vn_one.value, pan_number='EEEEE2026E')
wo = create_work_order(vendor, work_order_number='WO-E2E-001')


def payment(no, amount, status='Payment Done'):
    return PaymentRequest.objects.create(
        request_number=no, vendor=vendor, work_order=wo, gross_amount=Decimal(amount),
        status=status, invoice_date=TODAY - datetime.timedelta(days=20))


pay_done = payment('PR-E2E-001', '100000.00')
pay_spare = payment('PR-E2E-002', '40000.00')
pay_draft = payment('PR-E2E-003', '25000.00', status='Draft')
pay_closed = payment('PR-E2E-004', '30000.00')
pay_sent = payment('PR-E2E-005', '12000.00', status='Sent to Accounts')
pay_bounced = payment('PR-E2E-006', '8000.00', status='Payment Bounced')


def grant(name, funder, fy, project=ttp, season='Season 5', cities=(), status='Active', amount='500000'):
    g = CSRProject.objects.create(
        name=name, funder=funder, sanctioned_amount=Decimal(amount), project=project, season=season,
        financial_year=fy, start_date=datetime.date(2026, 4, 1), end_date=datetime.date(2027, 3, 31),
        status=status, description=f'{name}: seeded for the end-to-end run.')
    g.cities.set(cities)
    return g


g_main = grant('E2E Grant Alpha 2026-27', alpha, '2026-27', cities=[c_jaipur, c_ajmer, c_udaipur])
g_prev = grant('E2E Grant Alpha 2025-26', alpha, '2025-26', cities=[c_jaipur])
g_beta = grant('E2E Grant Beta 2026-27', beta, '2026-27', cities=[c_udaipur])
g_close = grant('E2E Grant To Close', alpha, '2026-27', cities=[c_ajmer])
g_closed = grant('E2E Grant Closed', alpha, '2025-26', cities=[c_ajmer])
g_bin = grant('E2E Grant Soft Deleted', beta, '2025-26', cities=[c_udaipur])

# Activities on the main grant, one per funder-visibility rule
past = TODAY - datetime.timedelta(days=10)
future = TODAY + datetime.timedelta(days=30)


def activity(title, typ, status, date, visible=True, city=c_jaipur, **kw):
    return CSRActivity.objects.create(
        project=g_main, activity_type=typ, title=title, status=status, date=date,
        trial_city=city, location='Sawai Mansingh Stadium', visible_to_client=visible, **kw)


a_done = activity('E2E Completed Visible Trial', t_trial, 'Completed', past, linked_trial=trial_a,
                  delivery_mode='Self')
a_hidden = activity('E2E Completed Hidden Workshop', t_workshop, 'Completed', past, visible=False,
                    workshop=prog2, delivery_mode='Self')
a_overdue = activity('E2E Planned Overdue Training', t_training, 'Planned', past,
                     training_programme=prog, delivery_mode='Self')
a_cancel = activity('E2E Cancelled Workshop', t_workshop, 'Cancelled', past, workshop=prog2,
                    delivery_mode='Self')
a_future = activity('E2E Planned Future Trial', t_trial, 'Planned', future, linked_trial=trial_a,
                    city=c_ajmer, delivery_mode='Self')
a_other_city = activity('E2E Completed Udaipur Trial', t_trial, 'Completed', past, linked_trial=trial_b,
                        city=c_udaipur, delivery_mode='Self')
CSRActivity.objects.create(project=g_beta, activity_type=t_trial, title='E2E Beta Only Activity',
                           status='Completed', date=past, trial_city=c_udaipur, visible_to_client=True,
                           linked_trial=trial_b, delivery_mode='Self')

r_vis = CSRReport.objects.create(project=g_main, title='E2E Visible Progress Report',
                                 report_type='Quarterly Progress', file_url='https://example.org/e2e-visible.pdf',
                                 document_date='2026-09-30', visible_to_client=True)
r_hid = CSRReport.objects.create(project=g_main, title='E2E Hidden Internal Report',
                                 report_type='Internal Review', file_url='https://example.org/e2e-hidden.pdf',
                                 document_date='2026-10-15', visible_to_client=False)

cwo = CSRWorkOrder.objects.create(project=g_main, reference='E2E-CSR-WO-1', title='E2E Grant Contract',
                                  amount=Decimal('500000'))
d_vis = CSRDeliverable.objects.create(work_order=cwo, title='E2E Visible Deliverable', target_count=100,
                                      completed_count=40, status='Pending')
d_hid = CSRDeliverable.objects.create(work_order=cwo, title='E2E Hidden Deliverable', target_count=5,
                                      status='Pending', visible_to_client=False)

CSRExpenseTag.objects.create(project=g_main, payment=pay_done, note='E2E ground staff')
CSRExpenseTag.objects.create(project=g_main, manual_amount=Decimal('20000'), note='E2E kit',
                             expense_date=past)
CSRExpenseTag.objects.create(project=g_close, manual_amount=Decimal('15000'), note='E2E close kit',
                             expense_date=past)
CSRExpenseTag.objects.create(project=g_closed, payment=pay_closed, note='E2E closed spend')

api = APIClient()
api.force_authenticate(User.objects.get(email=users['super']['email']))


def must(resp, code, what):
    if resp.status_code != code:
        raise SystemExit(f'SEED FAILED {what}: {resp.status_code} {getattr(resp, "data", resp.content)}')
    return resp


must(api.patch(f'/api/csr/projects/{g_closed.id}/', {'status': 'Closed'}, format='json'), 200, 'close grant')
must(api.delete(f'/api/csr/projects/{g_bin.id}/'), 204, 'soft delete grant')


def onboard(project, email, first):
    r = must(api.post('/api/csr/clients/', {
        'projectId': project.id, 'email': email, 'password': PW, 'firstName': first, 'lastName': 'Funder',
    }, format='json'), 201, f'onboard {email}')
    return r.data['clientUser']


fa = onboard(g_main, 'funder.alpha@e2e.test', 'Alpha')
fb = onboard(g_beta, 'funder.beta@e2e.test', 'Beta')

out = {
    'users': {**users,
              'funder_alpha': {'email': 'funder.alpha@e2e.test', 'password': PW, 'role': 'CSR_CLIENT',
                               'portalPath': fa.get('portalPath'), 'clientUserId': fa.get('id')},
              'funder_beta': {'email': 'funder.beta@e2e.test', 'password': PW, 'role': 'CSR_CLIENT',
                              'portalPath': fb.get('portalPath'), 'clientUserId': fb.get('id')}},
    'grants': {'main': g_main.id, 'prev': g_prev.id, 'beta': g_beta.id, 'to_close': g_close.id,
               'closed': g_closed.id, 'binned': g_bin.id},
    'grant_names': {'main': g_main.name, 'prev': g_prev.name, 'beta': g_beta.name,
                    'to_close': g_close.name, 'closed': g_closed.name, 'binned': g_bin.name},
    'funders': {'alpha': alpha.value, 'beta': beta.value},
    'ids': {'funder_alpha': alpha.id, 'funder_beta': beta.id, 'project': ttp.id,
            'project_no_trials': csr_proj.id, 'partner_category': pc_life.id,
            'programme': prog.id, 'programme2': prog2.id,
            'vendor_name_linked': vn_one.id, 'vendor_name_two': vn_two.id,
            'vendor_name_unlinked': vn_free.id, 'vendor': vendor.id,
            'type_trial': t_trial.id, 'type_workshop': t_workshop.id,
            'type_training': t_training.id, 'type_unused': t_unused.id,
            'csr_work_order': cwo.id, 'deliverable_visible': d_vis.id,
            'report_visible': r_vis.id, 'report_hidden': r_hid.id},
    'project': ttp.value, 'project_no_trials': csr_proj.value,
    'cities': {'jaipur': c_jaipur.id, 'ajmer': c_ajmer.id, 'udaipur': c_udaipur.id, 'kota': c_spare.id,
               'bikaner': c_other.id},
    'trials': {'a': trial_a.id, 'b': trial_b.id, 'other': trial_other.id},
    'activities': {'done': a_done.id, 'hidden': a_hidden.id, 'overdue': a_overdue.id, 'cancel': a_cancel.id,
                   'future': a_future.id, 'other_city': a_other_city.id},
    'activity_titles': {'done': a_done.title, 'hidden': a_hidden.title, 'overdue': a_overdue.title,
                        'cancel': a_cancel.title, 'future': a_future.title, 'other_city': a_other_city.title},
    'reports': {'visible': r_vis.title, 'hidden': r_hid.title},
    'deliverables': {'visible': d_vis.title, 'hidden': d_hid.title, 'hidden_id': d_hid.id},
    'payments': {'done': pay_done.request_number, 'spare': pay_spare.request_number,
                 'spare_id': pay_spare.id, 'draft': pay_draft.request_number, 'draft_id': pay_draft.id,
                 'sent': pay_sent.request_number, 'sent_id': pay_sent.id,
                 'bounced': pay_bounced.request_number, 'bounced_id': pay_bounced.id,
                 'done_id': pay_done.id, 'closed_id': pay_closed.id},
    'vendor_names': {'linked': vn_one.value, 'two': vn_two.value, 'unlinked': vn_free.value},
    'programmes': [prog.value, prog2.value],
    'activity_types': ['Trial', 'Workshop', 'Training', 'Unused Type'],
}
print('SEED_JSON=' + json.dumps(out))
