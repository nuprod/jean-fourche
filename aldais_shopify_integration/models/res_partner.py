from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    is_pickup_point_address = fields.Boolean(
        string='Pickup Point Address',
        copy=False,
        help=(
            "Delivery address of a Chronopost pickup point, created by the Shopify connector. "
            "It is archived once the delivery order of the sale order is validated."
        ),
    )
    pickup_point_recipient_name = fields.Char(
        string='Pickup Point Recipient',
        copy=False,
        help="Name of the person collecting the parcel, before the pickup point was added to the name.",
    )

    def _get_chronopost_contact_name(self):
        # The address name is "<person> - Point relais <relay>": print only the person's name.
        self.ensure_one()
        if self.is_pickup_point_address and self.pickup_point_recipient_name:
            return self.pickup_point_recipient_name
        return super()._get_chronopost_contact_name()

    def _archive_pickup_point_addresses_if_unused(self):
        """
        Archive the pickup point addresses that are no longer needed: no delivery order still
        to be done and no quotation still waiting for confirmation for this address.
        """
        partners = self.filtered(lambda p: p.is_pickup_point_address and p.active)
        if not partners:
            return

        open_pickings = self.env['stock.picking'].sudo().search([
            ('partner_id', 'in', partners.ids),
            ('state', 'not in', ('done', 'cancel')),
        ])
        open_orders = self.env['sale.order'].sudo().search([
            ('partner_shipping_id', 'in', partners.ids),
            ('state', 'in', ('draft', 'sent')),
        ])
        still_used = open_pickings.partner_id | open_orders.partner_shipping_id

        for partner in (partners - still_used).sudo():
            partner.active = False
            partner.message_post(body=(
                "Adresse de point relais archivée automatiquement après la validation "
                "du bon de livraison."
            ))
