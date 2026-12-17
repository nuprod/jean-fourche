from odoo import fields, models


class DeliveryCarrierCategRule(models.Model):
    """Poids minimum du mode de livraison quand la commande contient une catégorie donnée.

    Le mode est masqué si la commande contient au moins un article de la catégorie
    (ou d'une sous-catégorie) et pèse strictement moins que ``weight_min``, sauf si
    elle contient aussi un article d'une catégorie d'exception (ex. un vélo).
    """
    _name = 'delivery.carrier.categ.rule'
    _description = 'Règle de poids par catégorie du mode de livraison'
    _order = 'carrier_id, id'

    carrier_id = fields.Many2one(
        'delivery.carrier', string='Mode de livraison', required=True, ondelete='cascade',
        index=True,
    )
    categ_id = fields.Many2one(
        'product.category', string='Catégorie', required=True, ondelete='cascade',
    )
    weight_min = fields.Float(
        string='Exclu en dessous de (kg)', digits='Stock Weight', required=True,
        help="Si la commande contient un article de la catégorie, le mode n'est proposé "
             "qu'à partir de ce poids (inclus).",
    )
    except_categ_ids = fields.Many2many(
        'product.category',
        'delivery_carrier_categ_rule_except_rel',
        'rule_id',
        'categ_id',
        string='Sauf si la commande contient',
        help="La règle ne s'applique pas si la commande contient un article de l'une de ces "
             "catégories (sous-catégories comprises).",
    )
