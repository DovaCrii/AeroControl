from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from apps.core.choices import PURPOSE_CHOICES
from apps.core.forms import AeroModelForm
from .duplicates import (
    aircraft_with_registration,
    aircraft_with_serial,
    cost_center_with_code,
    operator_with_employee_id,
    operator_with_rut,
)
from .models import (
    Aircraft,
    AircraftAssignment,
    Assignment,
    CostCenter,
    Operator,
    OperatorAssignment,
    Qualification,
    QualificationType,
    normalize_registration,
    normalize_serial,
)
from .rut import employee_id_from_rut, normalize_rut, rut_is_valid


def offer_only_present_operators(form):
    """LV-369: el selector de personas ofrece sólo a quien está hoy en la empresa.

    El queryset por defecto de una FK trae **todas** las filas, archivadas y ex
    colaboradores incluidos. Lo ya elegido en un registro existente se conserva
    aunque hoy no calificaría: sacarlo del queryset lo borraría al guardar
    cualquier otra edición (el mismo criterio que `_roster` en operaciones).
    """
    field = form.fields.get("operator")
    if field is None:
        return
    condition = models.Q(is_active=True)
    kept = getattr(form.instance, "operator_id", None)
    if kept:
        condition |= models.Q(pk=kept)
    field.queryset = Operator.objects.filter(condition).order_by("full_name")


class CostCenterForm(AeroModelForm):
    # LV-34/LV-56: the contract administrator name is always required -- every
    # cost center must have one on file. "Responsible type" is a separate,
    # optional distinction on top of that: who the day-to-day contact is, if
    # different from the administrator above (an operator from the roster, or
    # someone external). It drives which extra field shows (JS in app.js) and
    # which the form validates/keeps.
    RESPONSIBLE_TYPES = [
        ("administrator", _("Same as administrator")),
        ("operator", _("Operator")),
        ("external", _("External contact")),
    ]
    responsible_type = forms.ChoiceField(
        choices=RESPONSIBLE_TYPES,
        label=_("Responsible type"),
        required=False,
        help_text=_(
            "Optional: pick this only if the day-to-day responsible contact "
            "differs from the contract administrator above."
        ),
    )
    field_order = [
        "code",
        "name",
        "contract_status",
        "operates_flights",
        "responsible",
        "responsible_type",
        "responsible_operator",
        "responsible_contact_name",
        "responsible_contact_email",
        # R8.4: above `notes` rather than at the end, where the (unordered)
        # quality thresholds land -- the site's location is part of who this
        # cost center is, not an acceptance criterion.
        "latitude",
        "longitude",
        "notes",
    ]

    class Meta:
        model = CostCenter
        # LV-16 dropped "Nombre" from the form; LV-19 brought it back as an
        # *optional* field: names shown in the list (e.g. "Casa Matriz",
        # "Levantamientos digital") were otherwise frozen -- there was no way to
        # set or fix a cost center's name without the Django admin.
        fields = [
            "code",
            "name",
            "contract_status",
            # LV-206: si en esta faena se vuela. Va junto a `contract_status`
            # porque son los dos ejes del mismo tipo —qué es esta faena hoy— y no
            # entre los datos de contacto.
            "operates_flights",
            "responsible",
            "responsible_operator",
            "responsible_contact_name",
            "responsible_contact_email",
            # LV-213: **cinco campos salen de este formulario**, decisión del
            # usuario mirando la ficha: *"quitar del centro de costo esta
            # información, no va por acá"*. Eran los criterios de aceptación del
            # levantamiento (`R7.4`: `required_gsd_cm`, `max_rmse_xy_cm`,
            # `max_rmse_z_cm`) y las coordenadas del sitio (`R8.4`: `latitude`,
            # `longitude`).
            #
            # **Se quitan del formulario y no sólo de la plantilla, y esa
            # distinción es toda la fila.** `LV-211` acaba de mostrar que un campo
            # declarado acá y ausente del HTML **se borra al guardar**, porque el
            # navegador no lo envía. Fuera de `fields`, el `ModelForm` no lo toca:
            # los valores que ya están en la base se conservan intactos, y era la
            # única forma de sacarlos de la pantalla sin perderlos.
            #
            # ⚠️ Lo que esto cuesta, y quedó dicho al usuario: las coordenadas de
            # la faena son lo que la pone en el selector de clima del panel
            # (`R8.4`/`LV-147`) cuando ningún permiso próximo trae las suyas. Una
            # faena nueva ya no podrá cargarlas desde la app —sólo por importación
            # o por el admin—, así que no aparecerá en ese selector. Los criterios
            # en blanco hacen que un entregable se registre **sin veredicto**, que
            # es lo que su propio texto de ayuda ya prometía.
            "notes",
        ]
        labels = {
            "code": _("Code"),
            "name": _("Name"),
            "contract_status": _("Contract status"),
            "responsible": _("Contract administrator name"),
            "responsible_operator": _("Responsible operator"),
            "responsible_contact_name": _("External contact name"),
            "responsible_contact_email": _("External contact email"),
            "required_gsd_cm": _("Required GSD (cm)"),
            "max_rmse_xy_cm": _("Maximum horizontal RMSE (cm)"),
            "max_rmse_z_cm": _("Maximum vertical RMSE (cm)"),
            "latitude": _("Site latitude"),
            "longitude": _("Site longitude"),
            "notes": _("Notes"),
        }
        help_texts = {
            "name": _("Optional descriptive name (e.g. Casa Matriz)."),
            # LV-474: la nota de una faena que opera se imprime en el informe mensual.
            "notes": _(
                "If this site operates, the note appears in the monthly report: do not "
                "write the names of people."
            ),
            "contract_status": _(
                "Closed keeps the cost center on the list (greyed, grouped "
                "after the active ones) instead of archiving it. A closed cost "
                "center no longer enters the records: permit coverage, monthly "
                "close and expiry digest."
            ),
            "responsible_operator": _(
                "Recipient of expiry digests. Use when the responsible person "
                "is in the operator roster."
            ),
            "responsible_contact_name": _(
                "Use instead of the operator when the responsible person is "
                "external to the system (an administrator, secretary, or "
                "safety officer). Also used for the digest if the operator "
                "above has no reachable email."
            ),
            # LV-10a: the "CC" prefix is fixed, not typed. Enforced in
            # clean_code so the stored value is always CC<number>.
            "code": _("Enter the number only; the CC prefix is added automatically."),
            "required_gsd_cm": _(
                "Survey acceptance criteria (ISO 9001 8.6), from the contract. "
                "Leave blank when none was agreed: a deliverable is then "
                "recorded without a pass/fail verdict rather than judged "
                "against an invented threshold."
            ),
            "latitude": _(
                "Optional: decimal degrees for the site where this contract "
                "operates (e.g. -33.4489). Used to show the weather on the "
                "dashboard when no upcoming permit carries its own coordinates."
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The three responsible fields are required conditionally (see clean),
        # not always -- only the one the chosen type uses.
        for name in (
            "responsible",
            "responsible_operator",
            "responsible_contact_name",
            "responsible_contact_email",
        ):
            self.fields[name].required = False
        # R3.3(b): optional -- closing a contract is an occasional action on
        # an existing record, not a fact every cost center needs on
        # creation. An omitted value falls back to "active" in clean(), not
        # to Django's ordinary empty-string handling for an unrequired
        # ChoiceField (which would otherwise save "" instead of a real
        # choice).
        self.fields["contract_status"].required = False
        # Preselect the type from the saved data when editing.
        if not self.is_bound and not self.fields["responsible_type"].initial:
            instance = self.instance
            if getattr(instance, "responsible_operator_id", None):
                self.fields["responsible_type"].initial = "operator"
            elif (
                instance.responsible_contact_name or instance.responsible_contact_email
            ):
                self.fields["responsible_type"].initial = "external"
            else:
                self.fields["responsible_type"].initial = "administrator"

    def clean(self):
        """LV-56: the contract administrator name is always required, no
        matter which responsible_type is chosen. responsible_type/its field
        is an independent, optional refinement -- require only the field the
        chosen type additionally uses, and clear the others so a switch of
        type never leaves stale data behind."""
        cleaned = super().clean()
        if not cleaned.get("contract_status"):
            cleaned["contract_status"] = "active"
            self.instance.contract_status = "active"
        if not cleaned.get("responsible"):
            self.add_error("responsible", _("Enter the contract administrator name."))
        rtype = cleaned.get("responsible_type")
        if rtype == "operator":
            if not cleaned.get("responsible_operator"):
                self.add_error(
                    "responsible_operator", _("Select the responsible operator.")
                )
            cleaned["responsible_contact_name"] = ""
            cleaned["responsible_contact_email"] = ""
        elif rtype == "external":
            if not cleaned.get("responsible_contact_name"):
                self.add_error(
                    "responsible_contact_name", _("Enter the external contact name.")
                )
            cleaned["responsible_operator"] = None
        else:  # administrator (or unset): the admin above IS the responsible
            cleaned["responsible_operator"] = None
            cleaned["responsible_contact_name"] = ""
            cleaned["responsible_contact_email"] = ""
        return cleaned

    def clean_code(self):
        """LV-10a: every cost-center code carries a fixed 'CC' prefix.

        Whatever the user types (with or without a leading CC) is normalised to
        uppercase 'CC' + the remainder, so the stored code is the single source
        of truth everywhere (list, __str__, exports, search). The 11 legacy
        codes were prefixed by a data migration.
        """
        raw = (self.cleaned_data.get("code") or "").strip().upper()
        remainder = raw[2:] if raw.startswith("CC") else raw
        remainder = remainder.strip()
        if not remainder:
            raise forms.ValidationError(_("Enter the cost-center number."))
        code = f"CC{remainder}"
        # LV-142: la comprobación va **después** de normalizar, sobre el valor
        # que de verdad se guarda -- escribir "738" teniendo "CC738" es el mismo
        # centro de costo. La `UniqueConstraint(["tenant", "code"])` existe desde
        # T3.2 pero nunca se validaba desde acá (ver
        # `AeroModelForm.validate_constraints`), así que un código repetido
        # llegaba al INSERT y devolvía 500 sin decir nada.
        existing = cost_center_with_code(
            code, tenant_id=self.instance.tenant_id, exclude_pk=self.instance.pk
        )
        if existing is not None:
            self.duplicate_of = existing
            values = {"code": existing.code, "name": existing.name or existing.code}
            if not existing.is_active:
                raise forms.ValidationError(
                    _(
                        "Cost center %(code)s exists as an archived record "
                        "(%(name)s). Restore it instead of creating a second one."
                    )
                    % values
                )
            raise forms.ValidationError(
                _("Cost center %(code)s already exists (%(name)s).") % values
            )
        return code


def check_open_contract(form, center):
    if center and center.contract_status == CostCenter.CONTRACT_CLOSED:
        form.add_error("cost_center", _("The contract of this cost center is closed."))


def lock_cost_center_on_edit(form):
    """LV-630: after registration the cost center changes only by moving.

    A disabled field ignores what is posted and keeps the stored value, so it
    shows as data and cannot be blanked.
    """
    if form.instance._state.adding:
        return
    field = form.fields["cost_center"]
    field.disabled = True
    field.help_text = _("It changes only by moving it, which keeps the history.")


class AircraftForm(AeroModelForm):
    can_see_maintenance = False

    class Meta:
        model = Aircraft
        fields = [
            "registration",
            "type",
            "model",
            "manufacturer",
            "year",
            "serial_number",
            "max_takeoff_weight_kg",
            "basic_weight_kg",
            "vlos",
            "parachute",
            "insurance_status",
            "insurance_expiry",
            "authorized_services",
            "cost_center",
            "status",
            "current_location",
            "current_site",
        ]
        labels = {
            "registration": _("Registration"),
            "type": _("Type"),
            "model": _("Model"),
            "manufacturer": _("Manufacturer"),
            "year": _("Year"),
            "serial_number": _("Serial number"),
            "max_takeoff_weight_kg": _("Maximum takeoff weight (kg)"),
            "basic_weight_kg": _("Basic weight (kg)"),
            "vlos": _("VLOS"),
            "parachute": _("Parachute"),
            "insurance_status": _("Insurance status"),
            "insurance_expiry": _("JAC insurance expiry"),
            "authorized_services": _("Authorized services"),
            "cost_center": _("Cost Center"),
            "status": _("Status"),
            "current_location": _("Current location"),
            "current_site": _("Current site"),
        }

    # LV-25: VLOS and parachute were free text that drifted; offer the values
    # actually in use as a dropdown instead. The options are built in __init__
    # from the column itself plus a small default set, and the row's own stored
    # value is always included -- so turning the field into a ChoiceField never
    # rejects a legacy value on edit (soft normalization, no data migration).
    VLOS_DEFAULTS = ("VLOS", "BVLOS")
    PARACHUTE_DEFAULTS = ("SI", "NO")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        lock_cost_center_on_edit(self)
        self._make_choice_field("vlos", self.VLOS_DEFAULTS, _("VLOS"))
        self._make_choice_field("parachute", self.PARACHUTE_DEFAULTS, _("Parachute"))

    def _make_choice_field(self, name, defaults, label):
        values = set(defaults)
        for raw in Aircraft.objects.exclude(**{name: ""}).values_list(name, flat=True):
            if raw and raw.strip():
                values.add(raw.strip())
        current = getattr(self.instance, name, "") or ""
        if current:
            values.add(current)
        choices = [("", "—")] + [(value, value) for value in sorted(values)]
        self.fields[name] = forms.ChoiceField(
            choices=choices, required=False, label=label
        )

    def clean_registration(self):
        """LV-142: la matrícula se compara en mayúsculas, no como se tipeó.

        `registration` es `unique=True` y Django ya atrapaba el duplicado
        **exacto**, pero el índice distingue caja: `rpa-7126` entraba conviviendo
        con `RPA-7126`. Normalizando antes de comparar, las dos son la misma, y
        el mensaje dice cuál es la que ya existe en vez del genérico de Django.
        """
        value = normalize_registration(self.cleaned_data.get("registration"))
        if not value:
            raise forms.ValidationError(_("Enter the registration."))
        existing = aircraft_with_registration(value, exclude_pk=self.instance.pk)
        if existing is not None:
            self.duplicate_of = existing
            raise forms.ValidationError(
                _(
                    "Registration %(value)s already belongs to another aircraft "
                    "(%(name)s). Registrations are compared in upper case."
                )
                % {"value": value, "name": existing.selector_label}
            )
        return value

    def clean_serial_number(self):
        """X.1/LV-142: se normaliza **antes** de validar, no en `save()`.

        `Aircraft.save()` pone el serial en mayúsculas y sin espacios, o sea
        **después** de que el formulario comprobó la unicidad. Existiendo
        `1581F5FHC245`, escribir `1581f5 fhc245` pasaba la validación y reventaba
        en el INSERT con un 500. Comparando el valor real, el error sale por el
        campo y dice de qué aeronave es el serial.
        """
        value = normalize_serial(self.cleaned_data.get("serial_number"))
        if value is None:
            # Nulo, no cadena vacía: varias aeronaves sin serial en ficha no
            # pueden colisionar en el índice único (X.1).
            return None
        existing = aircraft_with_serial(value, exclude_pk=self.instance.pk)
        if existing is not None:
            self.duplicate_of = existing
            raise forms.ValidationError(
                _(
                    "Serial number %(serial)s already belongs to %(name)s. "
                    "Serials are compared without spaces and in upper case."
                )
                % {"serial": value, "name": existing.registration}
            )
        return value

    def clean(self):
        # LV-20: a "site" only means something when the aircraft is on site.
        # The model guards this too, but on the form the raised error made
        # Save look broken (the 422 re-rendered without surfacing it): the user
        # picks Headquarters/Maintenance and the still-selected site blocks the
        # save. Clear it silently instead -- the location field is what they set.
        cleaned = super().clean()
        if self.instance._state.adding:
            check_open_contract(self, cleaned.get("cost_center"))
        if cleaned.get("current_location") != "on_site":
            cleaned["current_site"] = None
        self._check_workshop_hold(cleaned)
        return cleaned

    def _check_workshop_hold(self, cleaned):
        location, status = cleaned.get("current_location"), cleaned.get("status")
        if not location or not status:
            return
        hold = self.instance.workshop_block(location, status)
        if hold is None:
            return
        # `instance` still holds the stored values at this point.
        field = (
            "current_location"
            if location != self.instance.current_location
            else "status"
        )
        self.add_error(field, workshop_error(self, self.instance, hold))
        # Keep the three stored values: no second, confusing model error.
        for name in ("current_location", "current_site", "status"):
            cleaned.pop(name, None)


class OperatorForm(AeroModelForm):
    class Meta:
        model = Operator
        fields = [
            "employee_id",
            "full_name",
            # LV-177: auxiliares de orden y presentación, no el nombre de
            # registro. Van en el formulario porque el corte lo tiene que poder
            # arreglar quien mira la ficha: el comando propone, pero los casos
            # que no calzan en el patrón sólo los sabe una persona.
            "given_names",
            "surnames",
            "email",
            "phone",
            "rut",
            "dgac_credential",
            "credential_expiry",
            "operator_type",
            "address",
            "authorizations",
            "cost_center",
            "user",
        ]
        labels = {
            "employee_id": _("Employee ID"),
            "full_name": _("Full name"),
            "given_names": _("Given names"),
            "surnames": _("Surnames"),
            "email": _("Email"),
            "phone": _("Phone"),
            "rut": _("RUT"),
            "dgac_credential": _("DGAC credential"),
            "credential_expiry": _("DGAC credential expiry"),
            "operator_type": _("Operator type"),
            "address": _("Address"),
            "authorizations": _("Authorizations"),
            "cost_center": _("Cost Center"),
            "user": _("Linked user account"),
        }
        # LV-143 y LV-152: el formato esperado se dice en la pantalla, no sólo en
        # el mensaje de error. Van en el formulario y no en el modelo: un
        # `help_text` de campo costaría una migración de metadatos por un texto
        # de interfaz.
        help_texts = {
            "employee_id": _(
                "Leave it blank and it is derived from the RUT, as RUT-123456785."
            ),
            "surnames": _(
                "Optional. Only used to sort and show the roster by surname; "
                "the full name above is the one on record."
            ),
            "rut": _("With its check digit, e.g. 12345678-5. Dots are optional."),
            "authorizations": _(
                "Copy them exactly as the DGAC credential states them. They are "
                "not standardised on purpose: the wording varies."
            ),
        }

    # LV-152: la habilitación queda **junto a la credencial** de la que sale.
    # Estaba al final, después de la dirección, así que al dar de alta a alguien
    # con la credencial de la DGAC delante no aparecía donde se la busca -- el
    # pedido fue textual: "al momento de agregar un operador nuevo deben salir
    # las habilitaciones". No cambia `Meta.fields` ni lo que se guarda.
    field_order = [
        "employee_id",
        "full_name",
        "given_names",
        "surnames",
        "rut",
        "email",
        "phone",
        "dgac_credential",
        "credential_expiry",
        "authorizations",
        "operator_type",
        "cost_center",
        "address",
        "user",
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        lock_cost_center_on_edit(self)
        self.fields["user"].required = False
        self.fields["user"].queryset = get_user_model().objects.order_by("username")
        # LV-169: deja de ser obligatorio en la pantalla porque `Operator.clean()`
        # lo deriva del RUT. Sigue siendo obligatorio como dato: si no hay RUT
        # válido del que sacarlo, el modelo lo exige igual.
        self.fields["employee_id"].required = False

    def clean(self):
        """LV-169: el aviso de duplicado corre sobre el ID **derivado**.

        Es la mitad que se puede pasar por alto. `Operator.clean()` deriva el ID
        del RUT, pero la unicidad por tenant **no la valida Django desde acá**:
        `tenant` no está en el formulario, así que omite la constraint entera
        (ver `AeroModelForm.validate_constraints`). Sin este paso, un ID derivado
        que choque con uno existente viajaba hasta el `INSERT` y devolvía un 500
        sin decir de quién era el número — exactamente el 500 que `LV-142` fue a
        arreglar para el ID escrito a mano.

        Se deriva acá y no en `clean_employee_id` porque ahí el RUT todavía no
        está limpio: Django corre los `clean_<campo>` en el orden de
        `Meta.fields`, y `employee_id` va antes que `rut`.
        """
        cleaned = super().clean()
        if self.instance._state.adding:
            check_open_contract(self, cleaned.get("cost_center"))
        if cleaned.get("employee_id") or self.errors.get("rut"):
            return cleaned
        derived = employee_id_from_rut(cleaned.get("rut"))
        if not derived or not rut_is_valid(cleaned.get("rut")):
            return cleaned
        error = self._duplicate_employee_id_error(derived)
        if error is not None:
            self.add_error("employee_id", error)
        else:
            cleaned["employee_id"] = derived
        return cleaned

    def _duplicate_employee_id_error(self, value):
        """El aviso de ID repetido, o `None`. Lo comparten el escrito y el derivado."""
        existing = operator_with_employee_id(
            value, tenant_id=self.instance.tenant_id, exclude_pk=self.instance.pk
        )
        if existing is None:
            return None
        self.duplicate_of = existing
        values = {"value": value, "name": existing.full_name}
        if not existing.is_active:
            return forms.ValidationError(
                _(
                    "Employee ID %(value)s belongs to %(name)s, an archived "
                    "record. Restore that record instead of creating a "
                    "second one."
                )
                % values
            )
        return forms.ValidationError(
            _("Employee ID %(value)s already belongs to %(name)s.") % values
        )

    def clean_employee_id(self):
        """LV-142: el número de empleado repetido se avisa, no se estrella.

        `UniqueConstraint(["tenant", "employee_id"])` existe desde T3.2 pero
        nunca se validaba desde acá — `tenant` no está en el formulario y Django
        omite la constraint entera (ver `AeroModelForm.validate_constraints`), así
        que un duplicado llegaba al INSERT y devolvía 500 sin mensaje. Este
        chequeo existe **además** de esa red porque el mensaje tiene que decir de
        quién es el número; el genérico de Django no lo dice.

        La comparación es `__iexact`, más estricta que el índice de la base, así
        que un legado que difiera sólo en caja también se avisa. Por eso se valida
        **sólo cuando el valor cambia**: si no, editar el teléfono de una ficha
        cuyo número difiere en caja de otra existente sería imposible.

        **LV-169**: en blanco ya no es un error acá. Lo deriva `clean()` del RUT,
        y si no hay RUT válido del que sacarlo lo exige `Operator.clean()` — que
        es donde tiene que estar para cubrir también al admin y a un import.
        """
        value = (self.cleaned_data.get("employee_id") or "").strip()
        if not value:
            return value
        if value == (self.initial.get("employee_id") or "").strip():
            return value
        error = self._duplicate_employee_id_error(value)
        if error is not None:
            raise error
        return value

    def clean_rut(self):
        """LV-143: normaliza, y deja el duplicado a la vista para el enlace.

        El error **no se levanta acá**: lo levanta `Operator.clean()`, que es
        donde tiene que estar para que el admin, la API y un import queden
        cubiertos. Lo que este método agrega es lo que el modelo no puede dar —
        la fila concreta, para que la vista pueda ofrecer su ficha— y el valor ya
        canónico, así el formulario se re-dibuja con lo que se va a guardar.
        """
        value = normalize_rut(self.cleaned_data.get("rut"))
        if value and value != normalize_rut(self.initial.get("rut")):
            existing = operator_with_rut(
                value, tenant_id=self.instance.tenant_id, exclude_pk=self.instance.pk
            )
            if existing is not None:
                self.duplicate_of = existing
        return value


class OperatorDepartureForm(forms.Form):
    """LV-369: «Registrar salida de la empresa».

    Un formulario plano y no un `ModelForm` de `Operator`: lo que escribe no es la
    ficha sino un **acto** (`Operator.register_departure`), y un `ModelForm`
    volvería a correr toda `Operator.clean()` —RUT, credencial, ID de empleado—
    sobre una ficha legada que no tiene nada que ver con esto. La regla es la del
    modelo (`Operator.validate_departure`), no una copia.

    Motivo y nota son **opcionales y sensibles**: ver `Operator.departure_reason`.
    """

    left_company_on = forms.DateField(
        label=_("Left the company on"),
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        help_text=_("Today or earlier. A future departure is not recorded."),
    )
    departure_reason = forms.ChoiceField(
        label=_("Departure reason"),
        required=False,
        choices=[("", _("Not stated"))] + Operator.DEPARTURE_REASON_CHOICES,
        help_text=_("Optional. Only people who can edit operators can see it."),
    )
    departure_note = forms.CharField(
        label=_("Departure note"),
        required=False,
        max_length=200,
        widget=forms.TextInput(),
        help_text=_("Optional, short. Only people who can edit operators see it."),
    )

    def __init__(self, *args, **kwargs):
        from django.utils import timezone

        super().__init__(*args, **kwargs)
        today = timezone.localdate()
        self.fields["left_company_on"].initial = today
        self.fields["left_company_on"].widget.attrs["max"] = today.isoformat()
        self.fields["departure_note"].widget.attrs["autocomplete"] = "off"

    def clean(self):
        cleaned = super().clean()
        if self.errors.get("left_company_on"):
            return cleaned
        try:
            Operator.validate_departure(
                cleaned.get("left_company_on"),
                cleaned.get("departure_reason", ""),
                cleaned.get("departure_note", ""),
            )
        except ValidationError as exc:
            for field, messages_ in exc.message_dict.items():
                if field in self.fields:
                    for message in messages_:
                        self.add_error(field, message)
        return cleaned


class AssignmentForm(AeroModelForm):
    class Meta:
        model = Assignment
        fields = [
            "operator",
            "aircraft",
            "cost_center",
            "purpose",
            "purpose_detail",
            "start_date",
            "end_date",
            "status",
        ]
        labels = {
            "operator": _("Operator"),
            "aircraft": _("Aircraft"),
            "cost_center": _("Cost center"),
            "purpose": _("Operation or purpose"),
            "purpose_detail": _("Purpose detail"),
            "start_date": _("Start date"),
            "end_date": _("End date"),
            "status": _("Status"),
        }
        help_texts = {
            "purpose_detail": _("Required when purpose is 'Other'."),
        }

    # A previous __init__ here re-translated Assignment.STATUS_CHOICES at
    # runtime. That is no longer needed: the choices carry gettext_lazy labels
    # in the model, so the form picks up the active language on its own.
    # Verified identical output both ways before removing it.

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        offer_only_present_operators(self)
        # R5.5: registration alone doesn't distinguish "which M300" in a
        # dropdown with several of the same model.
        self.fields["aircraft"].label_from_instance = lambda obj: obj.selector_label

    def clean(self):
        cleaned = super().clean()
        operator = cleaned.get("operator")
        aircraft = cleaned.get("aircraft")
        start_date = cleaned.get("start_date")
        end_date = cleaned.get("end_date")
        status = cleaned.get("status")
        cost_center = cleaned.get("cost_center")
        if not operator or not aircraft or not start_date:
            return cleaned
        if status == "confirmed" and not cost_center:
            self.add_error(
                "cost_center",
                _("A confirmed assignment requires a cost center."),
            )
        end = end_date or start_date
        overlap = Assignment.objects.filter(
            is_active=True,
            operator=operator,
            start_date__lte=end,
        ).exclude(pk=self.instance.pk)
        overlap = overlap.filter(
            models.Q(end_date__isnull=True) | models.Q(end_date__gte=start_date)
        )
        if status == "confirmed" and overlap.filter(status="confirmed").exists():
            self.add_error(
                "operator",
                _("This operator already has a confirmed assignment in this period."),
            )

        aircraft_overlap = Assignment.objects.filter(
            is_active=True,
            aircraft=aircraft,
            start_date__lte=end,
        ).exclude(pk=self.instance.pk)
        aircraft_overlap = aircraft_overlap.filter(
            models.Q(end_date__isnull=True) | models.Q(end_date__gte=start_date)
        )
        if (
            status == "confirmed"
            and aircraft_overlap.filter(status="confirmed").exists()
        ):
            self.add_error(
                "aircraft",
                _("This aircraft already has a confirmed assignment in this period."),
            )
        return cleaned


LOCATION_KEEP = "keep"


class SectionedFormMixin:
    """Group the fields under headings without ever leaving one undrawn."""

    section_layout = ()
    #: Set by the view: whether the error may link to the maintenance record.
    can_see_maintenance = False

    def sections(self):
        left = [bound.name for bound in self.visible_fields()]
        grouped = []
        for heading, names in self.section_layout:
            chosen = [self[name] for name in names if name in left]
            left = [name for name in left if name not in names]
            if chosen:
                grouped.append((heading, chosen))
        if left:
            grouped.append((_("Other data"), [self[name] for name in left]))
        return grouped


def add_location_fields(form, aircraft=None, *, with_destination=True):
    """«Where is the equipment?», prefilled with where it is now.

    Without one aircraft (a batch) the first choice leaves each one as it is.
    """
    choices = [] if aircraft else [(LOCATION_KEEP, _("Do not change it"))]
    choices.append(("headquarters", _("Headquarters")))
    if with_destination:
        choices.append(("destination", _("At the destination cost center")))
    choices += [
        ("site", _("At a cost center (choose below)")),
        ("maintenance", _("In maintenance or workshop")),
    ]
    site_id = aircraft.current_site_id if aircraft else None
    if aircraft is None:
        initial = LOCATION_KEEP
    elif aircraft.current_location == "on_site":
        initial = "site"
    else:
        initial = aircraft.current_location
    form.fields["location"] = forms.ChoiceField(
        choices=choices,
        required=False,
        initial=initial,
        label=_("Where is the equipment?"),
        help_text=_(
            "It applies as soon as you save, even for a move with a later date."
        ),
    )
    form.fields["location_site"] = forms.ModelChoiceField(
        queryset=CostCenter.objects.filter(
            models.Q(is_active=True) | models.Q(pk=site_id)
        ).order_by("code"),
        required=False,
        initial=site_id,
        label=_("Cost center where it is"),
        help_text=_("Only when it is at a cost center."),
    )


def workshop_error(form, aircraft, hold):
    """The model's message, plus a link to the record for whoever may open it."""
    message = aircraft.workshop_block_message(hold)
    if form.can_see_maintenance:
        message = format_html(
            '{} <a href="{}">{}</a>',
            message,
            reverse("maintenance-detail", args=[hold.pk]),
            _("View open maintenance"),
        )
    return ValidationError(message, code="workshop_hold")


def check_location_fields(form, cleaned, aircraft=()):
    choice = cleaned.get("location")
    if choice == "site" and not cleaned.get("location_site"):
        form.add_error("location_site", _("Choose the cost center where it is."))
        return
    if not choice or choice == LOCATION_KEEP:
        return
    target = "on_site" if choice in ("site", "destination") else choice
    for plane in aircraft:
        hold = plane.workshop_block(target, plane.status)
        if hold is not None:
            form.add_error("location", workshop_error(form, plane, hold))
            return


def apply_location(form, resource, destination, user):
    """Write the chosen location through the model; only what the person changed."""
    data = form.cleaned_data
    choice = data.get("location")
    if not choice or choice == LOCATION_KEEP or not isinstance(resource, Aircraft):
        return False
    if not {"location", "location_site"} & set(form.changed_data):
        return False
    if choice == "destination":
        return resource.set_location("on_site", destination, user)
    if choice == "site":
        return resource.set_location("on_site", data["location_site"], user)
    return resource.set_location(choice, None, user)


class AircraftLocationForm(SectionedFormMixin, forms.Form):
    section_layout = ((_("Location"), ("location", "location_site")),)

    def __init__(self, *args, aircraft, **kwargs):
        super().__init__(*args, **kwargs)
        self.aircraft = aircraft
        add_location_fields(self, aircraft, with_destination=False)

    def clean(self):
        cleaned = super().clean()
        check_location_fields(self, cleaned, [self.aircraft])
        return cleaned


class MoveForm(SectionedFormMixin, forms.Form):
    """LV-631: destination, date and reason of a move."""

    section_layout = (
        (_("Destination"), ("cost_center", "date", "reason")),
        (_("Location"), ("location", "location_site")),
    )
    cost_center = forms.ModelChoiceField(
        queryset=CostCenter.objects.filter(is_active=True)
        .exclude(contract_status=CostCenter.CONTRACT_CLOSED)
        .order_by("code"),
        label=_("Destination cost center"),
    )
    date = forms.DateField(
        label=_("Moves on"),
        initial=timezone.localdate,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        help_text=_(
            "With a later date, the current assignment stays in force until the "
            "day before."
        ),
    )
    reason = forms.CharField(
        label=_("Reason"),
        max_length=250,
        required=False,
        help_text=_("Optional. It is kept in the movement history."),
    )

    def __init__(self, *args, resources, **kwargs):
        super().__init__(*args, **kwargs)
        self.resources = resources

    def clean(self):
        cleaned = super().clean()
        center = cleaned.get("cost_center")
        if center and any(r.tenant_id != center.tenant_id for r in self.resources):
            self.add_error(
                "cost_center", _("That cost center belongs to another organization.")
            )
        return cleaned


class OperatorMoveForm(MoveForm):
    pass


class AircraftMoveForm(MoveForm):
    def __init__(self, *args, resources, show_location=False, **kwargs):
        super().__init__(*args, resources=resources, **kwargs)
        if show_location:
            add_location_fields(self, resources[0] if len(resources) == 1 else None)

    def clean(self):
        cleaned = super().clean()
        check_location_fields(self, cleaned, self.resources)
        return cleaned


ASSIGNMENT_STATUS_HELP = _(
    "Planned: it starts to count on its start date. Active: in force. "
    "Finished: it is over. Cancelled: it never happened."
)


class OperatorAssignmentForm(SectionedFormMixin, AeroModelForm):
    """OPS-1 per-resource assignment: an operator anchored to a cost center.

    LV-17: the dates are not what the user tracks here -- the cost center and
    the status are. `start_date` (required on the model) is filled in with today
    on create, so it stays off the form. Editing an existing row keeps its date.

    No custom clean() needed: ModelForm._post_clean() calls instance.full_clean(),
    which runs ResourceAssignment.clean() (the overlap check) and attaches its
    errors to the right field.
    """

    class Meta:
        model = OperatorAssignment
        fields = [
            "operator",
            "cost_center",
            "status",
            "purpose",
            "purpose_detail",
        ]
        labels = {
            "operator": _("Operator"),
            "cost_center": _("Cost center"),
            "status": _("Status"),
            "purpose": _("Operation or purpose"),
            "purpose_detail": _("Purpose detail"),
        }
        help_texts = {
            "status": ASSIGNMENT_STATUS_HELP,
            "purpose_detail": _("Required when purpose is 'Other'."),
        }

    section_layout = (
        (_("Assignment"), ("operator", "cost_center")),
        (_("Status"), ("status",)),
        (_("Purpose"), ("purpose", "purpose_detail")),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        offer_only_present_operators(self)
        # start_date stays required on the model but off the form (LV-17). Set it
        # here, before validation runs: the overlap check reads start_date, so a
        # None left until save() would break _overlapping's date filter.
        if self.instance.start_date is None:
            from django.utils import timezone

            self.instance.start_date = timezone.localdate()


def open_status_choices(model):
    """A batch move offers only the states that leave the resource assigned."""
    return [
        (value, label)
        for value, label in model.STATUS_CHOICES
        if value in model.ACTIVE_STATUSES
    ]


def label_with_center(label, center):
    return f"{label} · {center.code}" if center else label


class OperatorBulkAssignForm(SectionedFormMixin, forms.Form):
    """LV-18: assign several operators to one cost center at once.

    Only the cost center, the operators and the status matter (no dates, per
    LV-17). Reassigning an operator already placed elsewhere moves them; see
    apps.registry.services.bulk_assign_operators.
    """

    section_layout = (
        (_("Assignment"), ("operators", "cost_center", "status")),
        (_("Purpose"), ("purpose", "purpose_detail")),
    )
    cost_center = forms.ModelChoiceField(
        queryset=CostCenter.objects.filter(is_active=True).order_by("code"),
        label=_("Cost center"),
    )
    operators = forms.ModelMultipleChoiceField(
        queryset=Operator.objects.filter(is_active=True).order_by("full_name"),
        label=_("Operators"),
        widget=forms.SelectMultiple(attrs={"size": 12}),
        help_text=_(
            "Select one or more. Each is assigned to the cost center above; "
            "an operator already assigned elsewhere is moved here."
        ),
    )
    status = forms.ChoiceField(
        choices=open_status_choices(OperatorAssignment),
        initial="active",
        label=_("Status"),
    )
    # R3.1: closed vocabulary (apps.core.choices), same as the other 4 forms
    # touched by this change -- optional here (LV-17), so the blank
    # "---------" choice stays valid.
    purpose = forms.ChoiceField(
        choices=[("", "---------"), *PURPOSE_CHOICES],
        required=False,
        label=_("Operation or purpose"),
    )
    purpose_detail = forms.CharField(
        max_length=250,
        required=False,
        label=_("Purpose detail"),
        help_text=_("Required when purpose is 'Other'."),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["operators"].queryset = Operator.objects.filter(
            is_active=True, left_company_on__isnull=True
        ).select_related("cost_center")
        self.fields["operators"].queryset = self.fields["operators"].queryset.order_by(
            "full_name"
        )
        # LV-631: each option says where the person is now.
        self.fields["operators"].label_from_instance = lambda obj: label_with_center(
            str(obj), obj.cost_center
        )

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("purpose") == "other" and not cleaned.get("purpose_detail"):
            self.add_error(
                "purpose_detail", _("Describe the purpose when 'Other' is selected.")
            )
        check_open_contract(self, cleaned.get("cost_center"))
        return cleaned


class AircraftBulkAssignForm(SectionedFormMixin, forms.Form):
    """R5.6: assign several aircraft to one cost center at once -- the same
    pattern as OperatorBulkAssignForm above (LV-18), which had no aircraft
    equivalent. See apps.registry.services.bulk_assign_aircraft.
    """

    section_layout = (
        (_("Assignment"), ("aircraft", "cost_center", "status")),
        (_("Location"), ("location", "location_site")),
        (_("Purpose"), ("purpose", "purpose_detail")),
    )
    cost_center = forms.ModelChoiceField(
        queryset=CostCenter.objects.filter(is_active=True).order_by("code"),
        label=_("Cost center"),
    )
    aircraft = forms.ModelMultipleChoiceField(
        queryset=Aircraft.objects.filter(is_active=True)
        .exclude(status="retired")
        .order_by("registration"),
        label=_("Aircraft"),
        widget=forms.SelectMultiple(attrs={"size": 12}),
        help_text=_(
            "Select one or more. Each is assigned to the cost center above; "
            "an aircraft already assigned elsewhere is moved here."
        ),
    )
    status = forms.ChoiceField(
        choices=open_status_choices(AircraftAssignment),
        initial="active",
        label=_("Status"),
    )
    purpose = forms.ChoiceField(
        choices=[("", "---------"), *PURPOSE_CHOICES],
        required=False,
        label=_("Operation or purpose"),
    )
    purpose_detail = forms.CharField(
        max_length=250,
        required=False,
        label=_("Purpose detail"),
        help_text=_("Required when purpose is 'Other'."),
    )

    def __init__(self, *args, show_location=False, **kwargs):
        super().__init__(*args, **kwargs)
        field = self.fields["aircraft"]
        field.queryset = field.queryset.select_related("cost_center")
        # R5.5 / LV-631: which airframe, and where it is assigned now.
        field.label_from_instance = lambda obj: label_with_center(
            obj.selector_label, obj.cost_center
        )
        if show_location:
            add_location_fields(self)

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("purpose") == "other" and not cleaned.get("purpose_detail"):
            self.add_error(
                "purpose_detail", _("Describe the purpose when 'Other' is selected.")
            )
        check_open_contract(self, cleaned.get("cost_center"))
        check_location_fields(self, cleaned, cleaned.get("aircraft") or [])
        return cleaned


class AircraftAssignmentForm(SectionedFormMixin, AeroModelForm):
    """OPS-1 per-resource assignment: an aircraft anchored to a cost center."""

    class Meta:
        model = AircraftAssignment
        fields = [
            "aircraft",
            "cost_center",
            "start_date",
            "end_date",
            "status",
            "purpose",
            "purpose_detail",
        ]
        labels = {
            "aircraft": _("Aircraft"),
            "cost_center": _("Cost center"),
            "start_date": _("Start date"),
            "end_date": _("End date"),
            "status": _("Status"),
            "purpose": _("Operation or purpose"),
            "purpose_detail": _("Purpose detail"),
        }
        help_texts = {
            "start_date": _("From this day the assignment counts."),
            "end_date": _("Leave it blank while there is no known end."),
            "status": ASSIGNMENT_STATUS_HELP,
            "purpose_detail": _("Required when purpose is 'Other'."),
        }

    section_layout = (
        (_("Assignment"), ("aircraft", "cost_center")),
        (_("Dates and status"), ("start_date", "end_date", "status")),
        (_("Location"), ("location", "location_site")),
        (_("Purpose"), ("purpose", "purpose_detail")),
    )

    def __init__(self, *args, show_location=False, **kwargs):
        super().__init__(*args, **kwargs)
        # R5.5: same reasoning as AssignmentForm above.
        self.fields["aircraft"].label_from_instance = lambda obj: obj.selector_label
        if show_location and not self.instance._state.adding:
            add_location_fields(self, self.instance.aircraft)

    def clean(self):
        cleaned = super().clean()
        plane = cleaned.get("aircraft")
        check_location_fields(self, cleaned, [plane] if plane else [])
        return cleaned


class QualificationForm(AeroModelForm):
    class Meta:
        model = Qualification
        fields = ["operator", "qualification_type", "issue_date", "expiry_date"]
        labels = {
            "operator": _("Operator"),
            "qualification_type": _("Qualification type"),
            "issue_date": _("Issue date"),
            "expiry_date": _("Expiry date"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        offer_only_present_operators(self)
        # B4.3/LV-1 parity: an empty catalog makes the required picker look
        # broken. Point at where to create the first type.
        if not QualificationType.objects.filter(is_active=True).exists():
            self.fields["qualification_type"].help_text = _(
                "No qualification types configured yet. Create one first."
            )


class QualificationTypeForm(AeroModelForm):
    class Meta:
        model = QualificationType
        fields = ["name", "code", "model_keywords"]
