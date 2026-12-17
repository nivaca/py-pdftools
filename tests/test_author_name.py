"""Las anotaciones nuevas nunca quedan sin autor: con Configuración > General > Autor vacío, el nombre de la
cuenta (su nombre completo, o el de usuario)."""

from py_pdftools.annotate import settings


def test_the_account_name_when_none_is_set(monkeypatch):
    assert settings.Settings(author="Ana").author_name() == "Ana"
    assert settings.Settings(author="  ").author_name() == settings.account_name()
    # (the full name of the account, from its GECOS field, only the name)
    import pwd

    class Entry:
        pw_gecos = "Ana Pérez,Room 3,555"

    monkeypatch.setattr(pwd, "getpwuid", lambda uid: Entry())
    assert settings.Settings().author_name() == "Ana Pérez"
    # Sin nombre completo, el de usuario
    Entry.pw_gecos = ""
    monkeypatch.setattr("getpass.getuser", lambda: "ana")
    assert settings.Settings().author_name() == "ana"
