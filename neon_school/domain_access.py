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
def domain_matrix():
    items = [('View students, groups, enrollments and schedules', READ['roster']),
             ('View guardian contacts and student notes', READ['contacts']),
             ('View payments, tariffs, coverage and debt', READ['finance']),
             ('View actual attendance', READ['attendance'])]
    for key, title in [('students','Create / edit students'), ('groups','Create / edit groups'),
                       ('enrollments','Create / edit enrollments'), ('seasons','Create / edit seasons'),
                       ('exceptions','Create / edit / delete exceptions'), ('payments','Record / correct / void payments'),
                       ('attendance','Record / edit / delete attendance'), ('pauses','Approve / edit / delete non-billable periods')]:
        items.append((title, {role for role in ROLES if key in WRITE[role]}))
    return items
