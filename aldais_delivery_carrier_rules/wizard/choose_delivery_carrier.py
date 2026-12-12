from odoo import api, models


class ChooseDeliveryCarrier(models.TransientModel):
    _inherit = 'choose.delivery.carrier'

    @api.depends('partner_id', 'order_id')
    def _compute_available_carrier(self):
        super()._compute_available_carrier()
        for rec in self:
            if rec.order_id:
                rec.available_carrier_ids = rec.available_carrier_ids.filtered(
                    lambda c: c._match_order_restrictions(rec.order_id)
                )
