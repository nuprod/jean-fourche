from odoo import _, fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    shopify_chronopost_relay_id = fields.Char(
        string='Shopify Chronopost Relay ID',
        help=(
            "Chronopost pickup point ID received from Shopify (order metafield "
            "'order.chronopost-relay-id'), set by the customer's checkout when the delivery "
            "method is a Chronopost pickup point."
        ),
    )

    def _resolve_shopify_chronopost_pickup_point(self):
        """
        Automatically set `chronopost_set_pickup_point_id` from the pickup point ID Shopify
        sent us, instead of requiring the "Get Locations" / "Set Location" manual steps.

        Shopify does not expose the pickup point's address, only its ID, so we still have to
        search Chronopost's pickup points for the delivery address (`get_locations`, already
        used by the manual flow) and match the result on `point_identifier`.
        """
        for order in self:
            relay_id = order.shopify_chronopost_relay_id
            if not relay_id or order.chronopost_set_pickup_point_id:
                continue

            if not order.carrier_id or not order.carrier_id.chronopost_product_code:
                order.message_post(body=_(
                    "Shopify a renvoyé un identifiant de point relais Chronopost (%s) pour cette "
                    "commande, mais le transporteur configuré n'est pas un transporteur Chronopost."
                ) % relay_id)
                continue

            try:
                order.get_locations()
            except Exception as ex:
                order.message_post(body=_(
                    "Échec de la recherche des points relais Chronopost pour l'identifiant "
                    "%(relay_id)s : %(error)s"
                ) % {'relay_id': relay_id, 'error': ex})
                order._mark_shipping_address_as_pickup_point(relay_id)
                continue

            point = order.chronopost_pickup_point_ids.filtered(
                lambda p: p.point_identifier == relay_id
            )[:1]
            order._mark_shipping_address_as_pickup_point(point.name or relay_id)
            if point:
                point.set_location()
            else:
                order.message_post(body=_(
                    "Le point relais Chronopost %s (reçu de Shopify) n'a pas été retrouvé parmi "
                    "les points relais disponibles pour l'adresse de livraison de cette commande."
                ) % relay_id)

    def _mark_shipping_address_as_pickup_point(self, point_label):
        """
        Make the delivery address created by the connector for a pickup point recognizable:
        rename it "<name> - Point relais <pickup point>" and flag it, so that it can be
        archived once the order is shipped (see `stock.picking._action_done`).
        """
        self.ensure_one()
        partner = self.partner_shipping_id
        if not partner or partner.is_pickup_point_address:
            return

        # Never rename the customer itself: only a separate delivery contact.
        if not partner.parent_id or partner == self.partner_id:
            self.message_post(body=_(
                "L'adresse de livraison (%s) est celle du client lui-même : elle n'a pas été "
                "renommée en adresse de point relais."
            ) % partner.display_name)
            return

        partner.sudo().write({
            'name': _("%(name)s - Point relais %(point)s") % {
                'name': partner.name,
                'point': (point_label or '').strip(),
            },
            'is_pickup_point_address': True,
            'pickup_point_recipient_name': partner.name,
        })
