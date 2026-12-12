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

        Le filtre s'applique au panier du site et à l'assistant « Ajouter une livraison »
        des commandes, en plus des règles d'Odoo (zone géographique, grille de prix).
    """,
    'author': 'Aldais',
    'category': 'Custom',
    'version': '17.0.1.0.0',
    'depends': ['delivery', 'website_sale'],
    'data': [
        'views/delivery_carrier_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
