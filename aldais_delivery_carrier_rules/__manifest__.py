{
    'name': 'Aldais - Restrictions des modes de livraison',
    'summary': "Filtre les modes de livraison selon le poids de la commande et des catégories d'articles exclues",
    'description': """
        Ajoute sur le mode de livraison (tâche xtrn-hosting #167) :

        - Poids min / Poids max (kg) : le mode n'est proposé que si
          poids min < poids de la commande <= poids max
          (poids max à 0 : pas de limite ; poids min à 0 : une commande de 0 kg passe).
        - Catégories d'exclusion : le mode n'est pas proposé si un article de la
          commande appartient à l'une de ces catégories ou à une sous-catégorie.
        - Règles par catégorie (catégorie + poids min) : le mode n'est pas proposé si la
          commande contient un article de la catégorie (sous-catégories comprises) et pèse
          moins que le poids min, sauf si elle contient un article d'une catégorie
          d'exception (ex. Geodis MES : Batteries 30 kg et Accessoires 20 kg, sauf Vélo).

        Prix des modes Geodis et Chronopost (tâche #270) : le tarif du transporteur est
        ignoré ; le prix est celui de l'article du mode dans la liste de prix de la
        commande, comme pour un mode à prix fixe (une liste de prix à 100 % de remise
        sur l'article rend donc la livraison gratuite).

        Le filtre s'applique au panier du site et à l'assistant « Ajouter une livraison »
        des commandes, en plus des règles d'Odoo (zone géographique, grille de prix).
    """,
    'author': 'Aldais',
    'category': 'Custom',
    'version': '17.0.1.3.2',
    'depends': ['delivery', 'website_sale', 'geodis_shipping_integration', 'chronopost_shipping_integration'],
    'data': [
        'security/ir.model.access.csv',
        'views/delivery_carrier_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
