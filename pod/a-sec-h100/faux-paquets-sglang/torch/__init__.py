"""Faux torch du faux venv de SGLang (répétitions à sec seulement) : la version et l'absence de carte."""
__version__ = "2.14.1+faux"


class version:  # noqa: N801  (comme torch.version)
    cuda = "13.0"


class cuda:  # noqa: N801  (comme torch.cuda)
    @staticmethod
    def is_available() -> bool:
        return False
