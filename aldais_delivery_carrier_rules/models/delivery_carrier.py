from odoo import fields, models


class DeliveryCarrier(models.Model):
    _inherit = 'delivery.carrier'

    x_weight_min = fields.Float(
        string='Poids min (proposé au-dessus de)',
        digits='Stock Weight',
        help="Le mode n'est proposé que si le poids de la commande est strictement supérieur "
             "à cette valeur (0 : pas de minimum).",
    )
    x_weight_max = fields.Float(
        string='Poids max (proposé jusqu\'à)',
        digits='Stock Weight',
        help="Le mode n'est proposé que si le poids de la commande est inférieur ou égal "
             "à cette valeur (0 : pas de limite).",
    )
    x_excluded_categ_ids = fields.Many2many(
        'product.category',
        'delivery_carrier_excluded_categ_rel',
        'carrier_id',
        'categ_id',
        string='Toujours exclu si la commande contient',
        help="Le mode n'est pas proposé si un article de la commande appartient à l'une de "
             "ces catégories ou à l'une de leurs sous-catégories.",
    )
    x_categ_rule_ids = fields.One2many(
        'delivery.carrier.categ.rule',
        'carrier_id',
        string='Exclu sous un poids si la commande contient',
        help="Le mode n'est pas proposé si la commande contient un article de la catégorie "
             "(sous-catégories comprises) et pèse moins que le poids minimum de la règle, "
             "sauf si elle contient aussi un article d'une catégorie d'exception.",
    )

    def _is_available_for_order(self, order):
        # Contrôle local d'abord : évite un calcul de tarif inutile (grille, transporteur).
        if not self._match_order_restrictions(order):
            return False
        return super()._is_available_for_order(order)

    def _match_order_restrictions(self, order):
        """Poids et catégories d'exclusion du mode, pour la commande ``order``."""
        self.ensure_one()
        order.ensure_one()
        if self.x_weight_min or self.x_weight_max:
            weight = order._get_estimated_weight()
            if self.x_weight_min and weight <= self.x_weight_min:
                return False
            if self.x_weight_max and weight > self.x_weight_max:
                return False
        if self.x_excluded_categ_ids:
            excluded = self.env['product.category'].search(
                [('id', 'child_of', self.x_excluded_categ_ids.ids)]
            )
            lines = order.order_line.filtered(
                lambda l: l.product_id and not l.is_delivery and not l.display_type
            )
            if lines.product_id.categ_id & excluded:
                return False
        if self.x_categ_rule_ids:
            lines = order.order_line.filtered(
                lambda l: l.product_id and not l.is_delivery and not l.display_type
            )
            order_categs = lines.product_id.categ_id
            weight = order._get_estimated_weight()
            for rule in self.x_categ_rule_ids:
                if weight >= rule.weight_min:
                    continue
                rule_categs = self.env['product.category'].search(
                    [('id', 'child_of', rule.categ_id.id)]
                )
                if not order_categs & rule_categs:
                    continue
                if rule.except_categ_ids and order_categs & self.env['product.category'].search(
                    [('id', 'child_of', rule.except_categ_ids.ids)]
                ):
                    continue
                return False
        return True

    # Tarif Geodis / Chronopost ignoré (tâche #270) : le prix est celui de l'article du
    # mode dans la liste de prix de la commande, comme un mode à prix fixe. Pas d'appel
    # au webservice pour le tarif (l'étiquette passe toujours par le transporteur).
    def geodis_rate_shipment(self, order):
        return self.fixed_rate_shipment(order)

    def chronopost_provider_rate_shipment(self, order):
        return self.fixed_rate_shipment(order)
