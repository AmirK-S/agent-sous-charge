"""Greffon « FP8 réparé » pour vLLM 0.32.0 (E3 v18, banc/kernel-plan.md section 2.16). Chargé par Python au démarrage de
chaque processus (le serveur et le moteur) quand ce dossier est en tête de PYTHONPATH.

**Il ne fait rien** tant que AGENT_FA4_FP8_PAGE n'est pas posé : le service par défaut reste intact.

Avec AGENT_FA4_FP8_PAGE=32 et AGENT_FA4_CUTE_DIR=<copie corrigée par kernel/fa4_fp8_pages/patcher.py> :
  1. `vllm.vllm_flash_attn.cute` (les noyaux FA4 en CuTe DSL) est chargé depuis la copie corrigée, jamais depuis les
     fichiers installés ;
  2. `FlashAttentionBackend._get_sm90_fa4_fp8_kv_block_size` rend 32 au lieu de 64 pour les têtes de 512 en FP8
     (vllm/v1/attention/backends/flash_attn.py, l. 298-324), et `get_preferred_block_size` ne relève plus la taille
     de bloc : avec `--block-size 16`, l'égalisation des pages donne 32 tokens aux couches pleines, et le plus petit
     commun multiple reste 32 (le journal de vLLM doit dire « kv lcm block sizes 32 »).
"""
import importlib.abc
import importlib.machinery
import importlib.util
import os
import sys

PAQUET = "vllm.vllm_flash_attn.cute"
BACKEND = "vllm.v1.attention.backends.flash_attn"


def actif():
    return bool(os.environ.get("AGENT_FA4_FP8_PAGE"))


def taille_page():
    v = int(os.environ["AGENT_FA4_FP8_PAGE"])
    if v % 16 or 64 % v:
        raise ValueError(f"AGENT_FA4_FP8_PAGE={v} : il faut un diviseur de 64, multiple de 16")
    return v


class _Redirection(importlib.abc.MetaPathFinder):
    """Charge PAQUET et ses sous-modules depuis la copie corrigée."""

    def __init__(self, dossier):
        self.dossier = os.path.abspath(dossier)

    def find_spec(self, fullname, path=None, target=None):
        if fullname != PAQUET and not fullname.startswith(PAQUET + "."):
            return None
        rel = fullname[len(PAQUET):].lstrip(".").split(".") if fullname != PAQUET else []
        base = os.path.join(self.dossier, *rel)
        if os.path.isdir(base):
            init = os.path.join(base, "__init__.py")
            return importlib.util.spec_from_file_location(fullname, init, submodule_search_locations=[base])
        fichier = base + ".py"
        if os.path.isfile(fichier):
            return importlib.util.spec_from_file_location(fullname, fichier)
        return None


class _ApresImport(importlib.abc.MetaPathFinder):
    """Corrige la classe du moteur d'attention juste après l'import de BACKEND."""

    def __init__(self, page):
        self.page = page
        self.fait = False

    def find_spec(self, fullname, path=None, target=None):
        if fullname != BACKEND or self.fait:
            return None
        self.fait = True
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec is None or spec.loader is None:
            return None
        chargeur, page = spec.loader, self.page

        class _Chargeur(importlib.abc.Loader):
            def create_module(self, spec_):
                return chargeur.create_module(spec_)

            def exec_module(self, module):
                chargeur.exec_module(module)
                corriger_backend(module, page)

        spec.loader = _Chargeur()
        return spec


def corriger_backend(module, page):
    cls = module.FlashAttentionBackend
    origine = cls._get_sm90_fa4_fp8_kv_block_size

    def taille_fp8(kv_cache_spec=None):
        v = origine(kv_cache_spec)
        return page if v == 64 else v

    taille_fp8.__wrapped__ = origine
    cls._get_sm90_fa4_fp8_kv_block_size = staticmethod(taille_fp8)
    pref = cls.get_preferred_block_size.__func__

    def preferee(klass, default_block_size):
        # Ne pas relever la taille de bloc pour le FP8 : les couches pleines prennent 32 par l'égalisation des pages.
        if origine() is not None:
            return default_block_size
        return pref(klass, default_block_size)

    cls.get_preferred_block_size = classmethod(preferee)
    cls._greffon_e3 = {"page_fp8": page}


def installer():
    if not actif():
        return False
    page = taille_page()
    dossier = os.environ.get("AGENT_FA4_CUTE_DIR")
    if not dossier or not os.path.isfile(os.path.join(dossier, "interface.py")):
        raise RuntimeError("AGENT_FA4_FP8_PAGE posé sans AGENT_FA4_CUTE_DIR valide (la copie corrigée de cute)")
    if PAQUET in sys.modules:
        raise RuntimeError(f"{PAQUET} déjà importé avant le greffon")
    sys.meta_path.insert(0, _ApresImport(page))
    sys.meta_path.insert(0, _Redirection(dossier))
    print(f"[greffon E3] FA4 FP8 à pages de {page}, noyaux depuis {dossier}", file=sys.stderr)
    return True


try:
    installer()
except Exception as e:  # noqa: BLE001
    # Python avale les erreurs de sitecustomize et continue : le service démarrerait alors sans le greffon, en
    # croyant l'avoir. On arrête le processus (SystemExit n'est pas avalé).
    print(f"[greffon E3] ERREUR : {e}", file=sys.stderr)
    raise SystemExit(3)
