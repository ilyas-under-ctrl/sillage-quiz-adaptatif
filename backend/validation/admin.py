from django.contrib import admin

from .models import Audit, CorrectionValidation, ElementAudit, RevueAudit

admin.site.register(CorrectionValidation)
admin.site.register(Audit)
admin.site.register(ElementAudit)
admin.site.register(RevueAudit)
