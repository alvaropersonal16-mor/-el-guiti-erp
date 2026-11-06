"""Preparación ficticia mediante Odoo shell; no instala módulos."""
from spike_odoo.protocol import FIXTURE, ReviewRequired


def setup(env):
    if env.cr.dbname != 'guiti_spike_f1' or not env.company.name.startswith('LAB GUITI'):
        raise ReviewRequired('Solo la empresa y base ficticias autorizadas')
    before = set(env['ir.module.module'].search([('state', '=', 'installed')]).mapped('name'))
    # No cambiar moneda, cuentas ni pedidos que el usuario creó al explorar.
    company = env['res.company'].search([('name', '=', 'LAB GUITI INTEGRACION')], limit=1)
    if not company:
        company = env['res.company'].with_context(import_file=True).create({'name': 'LAB GUITI INTEGRACION',
            'country_id': env.ref('base.es').id, 'currency_id': env.ref('base.EUR').id})
    env.ref('base.user_admin').write({'company_ids': [(4, company.id)]})
    # La creación de empresa puede proponer Peppol por país. El contexto de
    # importación oficial suprime esa instalación automática en este ensayo.
    env = env['res.company'].with_company(company).with_context(import_file=True).env
    if not company.chart_template:
        company.write({'country_id': env.ref('base.es').id, 'currency_id': env.ref('base.EUR').id})
        env['account.chart.template'].try_loading('es_pymes', company, install_demo=False)
    for name, (key, price) in FIXTURE.items():
        code = 'GUITI-LAB-' + key
        product = env['product.product'].search([('default_code', '=', code), ('company_id', '=', company.id)])
        if not product:
            env['product.product'].create({'name': name, 'default_code': code,
                'list_price': price / 100, 'company_id': company.id, 'type': 'service', 'available_in_pos': True,
                'taxes_id': [(6, 0, [])], 'supplier_taxes_id': [(6, 0, [])]})
    config = env['pos.config'].search([('name', '=', 'LAB GUITI - TPV ficticio'), ('company_id', '=', company.id)], limit=1)
    if not config:
        config = env['pos.config'].create({'name': 'LAB GUITI - TPV ficticio',
                                           'module_pos_restaurant': True, 'cash_control': False})
    if not config.floor_ids:
        floor = env['restaurant.floor'].create({'name': 'LAB GUITI', 'pos_config_ids': [(4, config.id)]})
        env['restaurant.table'].create({'floor_id': floor.id, 'table_number': 1, 'seats': 4})
    after = set(env['ir.module.module'].search([('state', '=', 'installed')]).mapped('name'))
    if before != after:
        raise ReviewRequired('La preparación intentó instalar módulos: revisar antes de confirmar')
    if config.currency_id.name != 'EUR':
        raise ReviewRequired('El TPV ficticio debe utilizar EUR')
    return {'config_id': config.id, 'company_id': company.id, 'odoo_user_id': env.ref('base.user_admin').id,
            'pos_url': f'http://127.0.0.1:18069/pos/ui/{config.id}', 'currency': 'EUR'}
