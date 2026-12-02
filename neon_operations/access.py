"""Single source of truth for module permissions and operator-facing help."""
ROLES = ('admin', 'manager', 'finance', 'instructor', 'viewer')
TABLES = ('seasons', 'students', 'groups', 'enrollments', 'exceptions', 'payments', 'attendance', 'pauses')
WRITE = {
    'admin': frozenset(TABLES), 'manager': frozenset(TABLES),
    'finance': frozenset({'payments'}), 'instructor': frozenset({'attendance'}),
    'viewer': frozenset(),
}
ALL = frozenset(ROLES)
FULL = ALL - {'instructor'}
AUDIT = frozenset({'admin', 'manager'})
ADMIN = frozenset({'admin'})
READ = {'roster': ALL, 'contacts': FULL, 'finance': FULL, 'attendance': ALL,
        'module_audit': AUDIT, 'account_audit': ADMIN, 'accounts': ADMIN, 'imports': AUDIT, 'diagnostic_submit': ALL, 'diagnostic_admin': ADMIN}

# Check a named read scope; callers must use a known scope from READ.
def can_read(role, scope):
    return role in READ[scope]

# Expose the same role sets used by the API as an operator-facing permission matrix.
def matrix():
    items = [('View students, groups, enrollments and schedules', READ['roster']),
             ('View guardian contacts and student notes', READ['contacts']),
             ('View payments, tariffs, coverage and debt', READ['finance']),
             ('View actual attendance', READ['attendance'])]
    for key, title in [('students','Create / edit students'), ('groups','Create / edit groups'),
                       ('enrollments','Create / edit enrollments'), ('seasons','Create / edit seasons'),
                       ('exceptions','Create / edit / delete exceptions'), ('payments','Record / correct / void payments'),
                       ('attendance','Record / edit / delete attendance'), ('pauses','Approve / edit / delete non-billable periods')]:
        items.append((title, {role for role in ROLES if key in WRITE[role]}))
    items += [('View module change history', READ['module_audit']),
              ('View account change history', READ['account_audit']),
              ('Manage accounts and roles', READ['accounts']), ('Validate and apply linked workbook imports', READ['imports']), ('Record and submit a diagnostic report', READ['diagnostic_submit']), ('View, download, acknowledge and delete diagnostic reports', READ['diagnostic_admin'])]
    return {'roles': list(ROLES), 'permissions': [{'label': label, 'allowed': {r: r in allowed for r in ROLES}} for label, allowed in items]}
