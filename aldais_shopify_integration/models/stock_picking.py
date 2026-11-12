from odoo import models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _action_done(self):
        res = super()._action_done()

        outgoing = self.filtered(
            lambda p: p.state == 'done' and p.picking_type_code == 'outgoing'
        )
        partners = outgoing.partner_id | outgoing.sale_id.partner_shipping_id
        partners._archive_pickup_point_addresses_if_unused()

        return res
