from django import forms
from django.utils.translation import gettext_lazy as _

from apps.core.models import OperationalTenant
from apps.core.forms import AeroModelForm
from apps.core.views import filter_or_none

from .models import (
    KanbanBoard,
    KanbanChecklistItem,
    KanbanLabel,
    KanbanStage,
    KanbanTask,
)


class KanbanBoardForm(AeroModelForm):
    class Meta:
        model = KanbanBoard
        fields = ["name", "description", "tenant"]
        # LV-22: an unlisted field renders Django's derived English label,
        # whose msgid is in no catalog -- English inside the Spanish UI.
        labels = {
            "name": _("Name"),
            "description": _("Description"),
            "tenant": _("Tenant"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tenant"].required = False
        self.fields["tenant"].queryset = OperationalTenant.objects.filter(
            is_active=True
        )


class KanbanStageForm(AeroModelForm):
    status_type = forms.ChoiceField(
        choices=KanbanStage.STATUS_TYPES, required=False, label=_("Status type")
    )

    class Meta:
        model = KanbanStage
        # `order` is intentionally omitted: column position is a technical field
        # the user never types -- it is assigned server-side on create (append at
        # the end) and changed only by drag-and-drop.
        fields = ["board", "name", "color", "status_type", "wip_limit"]
        labels = {
            "board": _("Board"),
            "name": _("Name"),
            "color": _("Color"),
            "status_type": _("Status type"),
            "wip_limit": _("WIP limit"),
        }


class KanbanTaskForm(AeroModelForm):
    labels = forms.ModelMultipleChoiceField(
        queryset=KanbanLabel.objects.none(), required=False
    )

    class Meta:
        model = KanbanTask
        # `order` is intentionally omitted: it is a technical position the user
        # never types -- set server-side when a task is added and changed only by
        # drag-and-drop. Editing a task keeps its existing order.
        fields = [
            "board",
            "stage",
            "title",
            "description",
            "assigned_to",
            "due_date",
            "priority",
            "labels",
        ]
        labels = {
            "board": _("Board"),
            "stage": _("Stage"),
            "title": _("Title"),
            "description": _("Description"),
            "assigned_to": _("Assigned to"),
            "due_date": _("Due date"),
            "priority": _("Priority"),
            "labels": _("Labels"),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        board_id = self.data.get("board") or getattr(self.instance, "board_id", None)
        if board_id:
            # `board` comes raw from the post: a malformed one matches nothing.
            self.fields["stage"].queryset = filter_or_none(
                KanbanStage.objects.all(), board_id=board_id, is_active=True
            )
            self.fields["labels"].queryset = filter_or_none(
                KanbanLabel.objects.all(), board_id=board_id, is_active=True
            )
        # Every active board used to be offered here, so a crafted POST could
        # move a task onto another tenant's board. When the view passes the
        # user, the choices narrow to that user's boards; callers that do not
        # (tests, shell) keep the old behaviour and rely on the view's checks.
        boards = KanbanBoard.objects.filter(is_active=True)
        if user is not None:
            from .selectors import accessible_boards

            boards = boards.filter(pk__in=accessible_boards(user).values("pk"))
        self.fields["board"].queryset = boards

    def clean(self):
        cleaned = super().clean()
        board = cleaned.get("board")
        stage = cleaned.get("stage")
        if board and stage and stage.board_id != board.id:
            self.add_error("stage", _("The stage must belong to the selected board."))
        return cleaned


class KanbanLabelForm(AeroModelForm):
    class Meta:
        model = KanbanLabel
        # `order` assigned server-side on create (append at the end).
        fields = ["board", "name", "color"]
        labels = {
            "board": _("Board"),
            "name": _("Name"),
            "color": _("Color"),
        }


class KanbanChecklistItemForm(AeroModelForm):
    class Meta:
        model = KanbanChecklistItem
        # `order` is set by the create view (item.order = items.count()), so it
        # was never actually read from this form.
        fields = ["title"]
        labels = {"title": _("Title")}
