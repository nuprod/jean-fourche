"""Confirmation des OF depuis XTRN Ordo (tâche xtrn-hosting #143).

XTRN appelle, avec le user « Atelier », une seule méthode par validation :
- ``xtrn_confirm_sf`` : valide 1 unité de l'OF SF le plus ancien du produit ;
- ``xtrn_confirm_pf`` : valide l'OF PF rattaché au vélo.
Tout se fait dans la transaction de l'appel : en cas d'erreur, rien n'est écrit.
Les méthodes ``xtrn_preview_*`` disent à XTRN quels n° de série demander.

Les catégories de composants arrivent en chemin complet (« All / PROD / VAE / MOTEUR »),
paramétrées côté XTRN ; les sous-catégories sont incluses.
"""
from odoo import _, api, models
from odoo.exceptions import UserError

OPEN_STATES = ('confirmed', 'progress', 'to_close')


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    # ------------------------------------------------------------------
    # Outils
    # ------------------------------------------------------------------
    @api.model
    def _xtrn_category(self, path):
        categ = self.env['product.category'].search([('complete_name', '=', path.strip())], limit=1)
        if not categ:
            raise UserError(_("Catégorie de produits « %s » introuvable.", path))
        return categ

    def _xtrn_raw_moves_in(self, categ):
        self.ensure_one()
        return self.move_raw_ids.filtered(
            lambda m: m.state not in ('done', 'cancel')
            and m.product_id.categ_id.parent_path.startswith(categ.parent_path))

    def _xtrn_required_components(self, categories):
        """Catégories (parmi ``categories``) pour lesquelles l'OF a un composant suivi
        par numéro de série : ce sont les n° à scanner."""
        self.ensure_one()
        required = []
        for path in categories or []:
            moves = self._xtrn_raw_moves_in(self._xtrn_category(path)).filtered(
                lambda m: m.has_tracking != 'none')
            if moves:
                required.append({'category': path,
                                 'products': moves.mapped('product_id.display_name')})
        return required

    def _xtrn_check_required(self, categories, components):
        """Chaque catégorie paramétrée présente dans l'OF doit avoir son n° scanné :
        on ne laisse pas Odoo choisir un moteur / traceur / batterie à la place de l'atelier."""
        self.ensure_one()
        components = components or {}
        for req in self._xtrn_required_components(categories):
            if not (components.get(req['category']) or '').strip():
                raise UserError(_("Le numéro de série de %s est obligatoire.",
                                  ', '.join(req['products'])))

    def _xtrn_check_open(self):
        self.ensure_one()
        if self.state not in OPEN_STATES:
            raise UserError(_("L'OF %(mo)s n'est pas à produire (état : %(state)s).",
                              mo=self.name, state=self.state))

    def _xtrn_produced_lot(self, serial):
        """Lot du produit fabriqué : créé s'il n'existe pas, refusé s'il a déjà servi."""
        self.ensure_one()
        serial = (serial or '').strip()
        if not serial:
            raise UserError(_("Le numéro de série de %s est obligatoire.", self.product_id.display_name))
        Lot = self.env['stock.lot']
        lot = Lot.search([('name', '=', serial), ('product_id', '=', self.product_id.id),
                          ('company_id', 'in', (self.company_id.id, False))], limit=1)
        if lot:
            if self._is_finished_sn_already_produced(lot) or lot.quant_ids.filtered(
                    lambda q: q.location_id.usage == 'internal' and q.quantity > 0):
                raise UserError(_("Le numéro de série %(sn)s de %(product)s existe déjà.",
                                  sn=serial, product=self.product_id.display_name))
            return lot
        return Lot.create({'name': serial, 'product_id': self.product_id.id,
                           'company_id': self.company_id.id})

    def _xtrn_assign_component(self, path, serial):
        """Consomme exactement le lot ``serial`` sur le composant de la catégorie ``path``.
        Le lot n'est jamais créé : il doit exister et être en stock à l'emplacement de l'OF."""
        self.ensure_one()
        serial = (serial or '').strip()
        moves = self._xtrn_raw_moves_in(self._xtrn_category(path)).filtered(
            lambda m: m.has_tracking != 'none')
        if not moves:
            raise UserError(_("L'OF %(mo)s n'a pas de composant suivi dans la catégorie « %(categ)s ».",
                              mo=self.name, categ=path))
        products = moves.product_id
        if not serial:
            raise UserError(_("Le numéro de série de %s est obligatoire.",
                              ', '.join(products.mapped('display_name'))))
        # N° exact, ou le même n° saisi chez JF avec des espaces autour (cas réel).
        lots = self.env['stock.lot'].search([
            ('name', 'ilike', serial), ('product_id', 'in', products.ids),
        ]).filtered(lambda l: l.name.strip() == serial)
        quants = self.env['stock.quant'].search([
            ('lot_id', 'in', lots.ids),
            ('location_id', 'child_of', self.location_src_id.id),
            ('quantity', '>', 0),
        ])
        quant = quants.filtered(lambda q: q.lot_id.name == serial)[:1] or quants[:1]
        lot = quant.lot_id
        if not lots:
            raise UserError(_("Numéro de série du produit %(product)s indisponible : %(sn)s "
                              "(inconnu)", product=', '.join(products.mapped('display_name')),
                              sn=serial))
        if not quant:
            raise UserError(_("Numéro de série du produit %(product)s indisponible : %(sn)s "
                              "(pas en stock dans %(loc)s)",
                              product=', '.join(products.mapped('display_name')), sn=serial,
                              loc=self.location_src_id.display_name))
        if self.env['stock.quant'].search_count([
                ('lot_id', '=', lot.id), ('location_id.usage', '=', 'production'), ('quantity', '>', 0)]):
            raise UserError(_("Numéro de série du produit %(product)s indisponible : %(sn)s "
                              "(déjà consommé par une autre fabrication)",
                              product=lot.product_id.display_name, sn=serial))
        move = moves.filtered(lambda m: m.product_id == lot.product_id)[:1]
        move.move_line_ids.unlink()
        # Le n° scanné est physiquement dans les mains de l'atelier : s'il était réservé
        # ailleurs (autre OF, BL...), on libère cette réservation, qui sera refaite plus tard.
        reserved_elsewhere = self.env['stock.move.line'].search([
            ('lot_id', '=', lot.id),
            ('state', 'not in', ('done', 'cancel')),
            ('move_id', '!=', move.id),
        ])
        if reserved_elsewhere.filtered('picked'):
            raise UserError(_("Numéro de série du produit %(product)s indisponible : %(sn)s "
                              "(déjà consommé sur %(ref)s)", product=lot.product_id.display_name,
                              sn=serial, ref=', '.join(reserved_elsewhere.mapped('reference'))))
        reserved_elsewhere.unlink()
        self.env['stock.move.line'].create({
            'move_id': move.id,
            'product_id': move.product_id.id,
            'product_uom_id': move.product_id.uom_id.id,
            'lot_id': lot.id,
            'quantity': 1,
            'location_id': quant.location_id.id,
            'location_dest_id': move.location_dest_id.id,
            'picked': True,
        })
        move.picked = True
        return lot

    def _xtrn_check_tracked_components(self):
        """Erreur explicite si un composant suivi n'a pas de n° de série (aucun réservé)."""
        self.ensure_one()
        moves = self.move_raw_ids.filtered(
            lambda m: m.state not in ('done', 'cancel') and m.has_tracking != 'none')
        for move in moves:
            lines = move.move_line_ids.filtered('quantity')
            with_lot = sum(lines.filtered('lot_id').mapped('quantity'))
            if lines.filtered(lambda ml: not ml.lot_id) or with_lot < move.should_consume_qty:
                raise UserError(_("Numéro de série du produit %s indisponible",
                                  move.product_id.display_name))

    def _xtrn_mark_done(self):
        """Valide 1 unité ; s'il en reste, crée un reliquat (pas d'assistant)."""
        self.ensure_one()
        remaining = self.product_qty - self.qty_produced - self.qty_producing
        to_backorder = self.ids if remaining > 0 else []
        mo = self.with_context(skip_backorder=True, mo_ids_to_backorder=to_backorder,
                               skip_consumption=True, skip_redirection=True)
        res = mo.button_mark_done()
        if self.state != 'done':
            raise UserError(_("L'OF %(mo)s n'a pas pu être validé (%(res)s).", mo=self.name, res=res))
        backorder = self.procurement_group_id.mrp_production_ids.filtered(
            lambda p: p.id > self.id and p.state in OPEN_STATES and p.backorder_sequence)[:1]
        return {
            'production_id': self.id,
            'production': self.name,
            'lot': self.lot_producing_id.name,
            'backorder': backorder.name or False,
        }

    def _xtrn_produce_one(self, serial, components, categories=None):
        """Tronc commun SF/PF : lot produit, quantité 1, composants scannés, validation.
        ``categories`` : toutes les catégories paramétrées côté XTRN pour cet écran."""
        self.ensure_one()
        self._xtrn_check_open()
        self._xtrn_check_required(categories, components)
        self.action_assign()
        lot = self._xtrn_produced_lot(serial)
        self.lot_producing_id = lot
        self.qty_producing = 1
        self._set_qty_producing()
        for path, sn in (components or {}).items():
            if (sn or '').strip():
                self._xtrn_assign_component(path, sn)
        # « Odoo consomme la nomenclature » : tout ce qui est à consommer est prélevé,
        # y compris les composants suivis à consommation manuelle (SF réservé...).
        self.move_raw_ids.filtered(
            lambda m: m.state not in ('done', 'cancel') and m.quantity).picked = True
        self._xtrn_check_tracked_components()
        return lot

    # ------------------------------------------------------------------
    # SF
    # ------------------------------------------------------------------
    @api.model
    def _xtrn_oldest_sf(self, product_id):
        mo = self.search([('product_id', '=', int(product_id)), ('state', 'in', OPEN_STATES)],
                         order='date_start, id', limit=1)
        if not mo:
            product = self.env['product.product'].browse(int(product_id)).exists()
            raise UserError(_("Aucun OF ouvert pour le semi-fini %s.",
                              product.display_name or product_id))
        return mo

    @api.model
    def xtrn_preview_sf(self, product_id, categories=None):
        """OF SF qui serait validé + catégories de composants à scanner."""
        mo = self._xtrn_oldest_sf(product_id)
        return {'production_id': mo.id, 'production': mo.name,
                'required': mo._xtrn_required_components(categories)}

    @api.model
    def xtrn_confirm_sf(self, vals):
        """vals = {'product_id': id du SF, 'serial': n° du cadre,
                   'categories': [catégories paramétrées (moteur, traceur...)],
                   'components': {chemin de catégorie: n° de série}}"""
        mo = self._xtrn_oldest_sf(vals.get('product_id'))
        mo._xtrn_produce_one(vals.get('serial'), vals.get('components'), vals.get('categories'))
        return mo._xtrn_mark_done()

    # ------------------------------------------------------------------
    # PF
    # ------------------------------------------------------------------
    @api.model
    def _xtrn_pf(self, production_id):
        mo = self.browse(int(production_id or 0)).exists()
        if not mo:
            raise UserError(_("OF introuvable (id %s).", production_id))
        if mo.state == 'done':
            # OF de plusieurs vélos déjà validé pour un autre vélo : XTRN n'a pas
            # encore resynchronisé, on prend le reliquat ouvert du même produit.
            backorder = mo.procurement_group_id.mrp_production_ids.filtered(
                lambda p: p.state in OPEN_STATES and p.product_id == mo.product_id
            ).sorted('id')[:1]
            if backorder:
                return backorder
        return mo

    @api.model
    def xtrn_preview_pf(self, production_id, categories=None):
        mo = self._xtrn_pf(production_id)
        mo._xtrn_check_open()
        return {'production_id': mo.id, 'production': mo.name,
                'required': mo._xtrn_required_components(categories)}

    @api.model
    def xtrn_confirm_pf(self, vals):
        """vals = {'production_id': id de l'OF PF, 'serial': n° du vélo,
                   'paravol': bicycode (facultatif),
                   'categories': [catégories paramétrées (batterie...)],
                   'components': {chemin de catégorie: n° de série}}
        Les autres composants suivis (dont le SF) prennent le lot réservé par Odoo."""
        mo = self._xtrn_pf(vals.get('production_id'))
        lot = mo._xtrn_produce_one(vals.get('serial'), vals.get('components'), vals.get('categories'))
        paravol = (vals.get('paravol') or '').strip()
        if paravol:
            if 'x_studio_paravol' not in lot._fields:
                raise UserError(_("Champ Paravol (x_studio_paravol) absent des numéros de série."))
            lot.x_studio_paravol = paravol
        return mo._xtrn_mark_done()
