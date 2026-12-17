from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestCarrierRestrictions(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Client test'})
        cls.categ_velo = cls.env['product.category'].create({'name': 'Vélo test'})
        cls.categ_velo_child = cls.env['product.category'].create(
            {'name': 'VAE test', 'parent_id': cls.categ_velo.id})
        cls.categ_other = cls.env['product.category'].create({'name': 'Accessoire test'})
        cls.accessory = cls.env['product.product'].create(
            {'name': 'Accessoire', 'type': 'consu', 'weight': 2.5, 'categ_id': cls.categ_other.id})
        cls.velo = cls.env['product.product'].create(
            {'name': 'VAE', 'type': 'consu', 'weight': 25, 'categ_id': cls.categ_velo_child.id})
        ship = cls.env['product.product'].create({'name': 'Port', 'type': 'service'})
        cls.carrier = cls.env['delivery.carrier'].create(
            {'name': 'Test', 'delivery_type': 'fixed', 'product_id': ship.id})

    def _order(self, product, qty):
        return self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {'product_id': product.id, 'product_uom_qty': qty})],
        })

    def test_no_restriction(self):
        self.assertTrue(self.carrier._is_available_for_order(self._order(self.velo, 1)))

    def test_weight_bounds(self):
        self.carrier.write({'x_weight_min': 5, 'x_weight_max': 10})
        self.assertFalse(self.carrier._is_available_for_order(self._order(self.accessory, 2)))  # 5 kg
        self.assertTrue(self.carrier._is_available_for_order(self._order(self.accessory, 3)))   # 7.5 kg
        self.assertTrue(self.carrier._is_available_for_order(self._order(self.accessory, 4)))   # 10 kg
        self.assertFalse(self.carrier._is_available_for_order(self._order(self.accessory, 5)))  # 12.5 kg

    def test_weight_max_zero_is_unlimited(self):
        self.carrier.write({'x_weight_min': 0, 'x_weight_max': 0})
        self.assertTrue(self.carrier._is_available_for_order(self._order(self.velo, 10)))

    def test_excluded_category_with_children(self):
        self.carrier.x_excluded_categ_ids = self.categ_velo
        self.assertFalse(self.carrier._is_available_for_order(self._order(self.velo, 1)))
        self.assertTrue(self.carrier._is_available_for_order(self._order(self.accessory, 1)))

    def test_backend_wizard(self):
        self.carrier.write({'x_weight_max': 5})
        order = self._order(self.velo, 1)
        wizard = self.env['choose.delivery.carrier'].create(
            {'order_id': order.id, 'carrier_id': self.carrier.id})
        self.assertNotIn(self.carrier, wizard.available_carrier_ids)

    def test_integration_price_from_product_pricelist(self):
        ship = self.env['product.product'].create(
            {'name': 'Port Geodis', 'type': 'service', 'list_price': 45.0, 'taxes_id': [(5, 0, 0)]})
        for delivery_type in ('geodis', 'chronopost_provider'):
            carrier = self.carrier.copy({'delivery_type': delivery_type, 'product_id': ship.id})
            order = self._order(self.accessory, 1)
            order.pricelist_id = self.env['product.pricelist'].create({'name': 'Public'})
            self.assertEqual(carrier.rate_shipment(order)['price'], 45.0)
            order.pricelist_id = self.env['product.pricelist'].create({
                'name': 'Livraison offerte',
                'item_ids': [(0, 0, {'applied_on': '0_product_variant', 'product_id': ship.id,
                                     'compute_price': 'percentage', 'percent_price': 100})],
            })
            self.assertEqual(carrier.rate_shipment(order)['price'], 0.0)

    def test_categ_rule_min_weight(self):
        # Règle Geodis MES : « Accessoires » → exclu sous 20 kg (20 kg pile : proposé).
        self.carrier.x_categ_rule_ids = [(0, 0, {'categ_id': self.categ_other.id, 'weight_min': 20})]
        self.assertFalse(self.carrier._is_available_for_order(self._order(self.accessory, 4)))  # 10 kg
        self.assertTrue(self.carrier._is_available_for_order(self._order(self.accessory, 8)))   # 20 kg
        # Commande sans article de la catégorie : la règle ne s'applique pas.
        self.assertTrue(self.carrier._is_available_for_order(self._order(self.velo, 0.2)))     # 5 kg

    def test_categ_rule_children_and_mixed_order(self):
        # « Vélo test » → 30 kg, sous-catégorie comprise ; commande mixte : contient au moins un.
        self.carrier.x_categ_rule_ids = [(0, 0, {'categ_id': self.categ_velo.id, 'weight_min': 30})]
        self.assertFalse(self.carrier._is_available_for_order(self._order(self.velo, 1)))  # 25 kg
        order = self._order(self.velo, 1)
        order.order_line = [(0, 0, {'product_id': self.accessory.id, 'product_uom_qty': 2})]  # 30 kg
        self.assertTrue(self.carrier._is_available_for_order(order))

    def test_categ_rule_backend_wizard(self):
        self.carrier.x_categ_rule_ids = [(0, 0, {'categ_id': self.categ_other.id, 'weight_min': 20})]
        wizard = self.env['choose.delivery.carrier'].create(
            {'order_id': self._order(self.accessory, 1).id, 'carrier_id': self.carrier.id})
        self.assertNotIn(self.carrier, wizard.available_carrier_ids)

    def test_categ_rule_except_categ(self):
        # Accessoires sous 20 kg exclus, sauf si la commande contient un vélo.
        self.carrier.x_categ_rule_ids = [(0, 0, {
            'categ_id': self.categ_other.id, 'weight_min': 20,
            'except_categ_ids': [(6, 0, self.categ_velo.ids)]})]
        self.assertFalse(self.carrier._is_available_for_order(self._order(self.accessory, 1)))
        order = self._order(self.velo, 0.5)  # 12,5 kg, vélo en sous-catégorie
        order.order_line = [(0, 0, {'product_id': self.accessory.id, 'product_uom_qty': 1})]
        self.assertTrue(self.carrier._is_available_for_order(order))
