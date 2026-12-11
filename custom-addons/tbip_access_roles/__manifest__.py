{
    'name': 'ImpactPRO Access Management',
    'version': '18.0.0.3',
    'summary': 'Role-based access control for users within IFMIS.',
    'description': """
        ImpactPRO Access Roles
        ======================

        This module provides a comprehensive role-based access control system
        allowing administrators to define and manage user permissions through
        configurable access roles.

        Features
        --------
        - Create Access Roles with specific group-based permissions
        - Role Management to centrally control restrictions per role
        - Hide specific menus, buttons, tabs, filters, and group-by options
        - Make fields readonly, invisible, or required per role
        - Control model-level access: hide create, delete, duplicate,
          archive, and export actions
        - Hide specific reports and server actions per model
        - Apply domain-based record restrictions per role
        - Disable debug mode and chatter per role
        - Make the entire system read-only for a role

        Configuration
        -------------
        1. Navigate to Access Role > Role Management > Access Roles.
        2. Create an Access Role and assign the desired groups/permissions.
        3. Create a Role Management record:
           - Link one or more Access Roles
           - Configure menu hiding, button/tab hiding, field access,
             model access restrictions, filter/groupby hiding, and
             domain-based restrictions under the respective tabs.
        4. Go to Settings > Users and assign the Access Role to users.

        Usage
        -----
        Once a role is assigned, the user will see a restricted interface
        based on the configured role management rules. Restrictions apply
        to menus, views, fields, buttons, filters, reports, and actions.
    """,
    'category': 'Security',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'license': 'LGPL-3',
    'depends': ['base', 'mail', 'web'],
    'data': [
        'security/access_roles_security.xml',
        'security/ir.model.access.csv',
        'views/access_role_views.xml',
        'views/role_management_views.xml',
        'views/res_users_views.xml',
        'views/domain_model_views.xml',
        'views/access_role_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbip_access_roles/static/src/js/chatter.js',
            'tbip_access_roles/static/src/js/debug.js',
            'tbip_access_roles/static/src/js/views/list_controller.js',
            'tbip_access_roles/static/src/js/views/form_controller.js',
            'tbip_access_roles/static/src/js/x2many.js',
            'tbip_access_roles/static/src/js/form_cog_menu.js',
        ],
    },
    'images': 'tbip_access_roles/static/description/icon.png',
    'application': True,
    'installable': True,
}
