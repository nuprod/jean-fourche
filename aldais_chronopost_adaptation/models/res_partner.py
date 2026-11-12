from odoo import models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def _get_chronopost_contact_name(self):
        """Name of the person printed on Chronopost labels (hook, overridden elsewhere)."""
        self.ensure_one()
        return self.name or ''
