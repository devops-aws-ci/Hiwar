"""Message search: terms, access control, filters."""


def _post(client, headers, channel_id, content):
    return client.post(f"/api/channels/{channel_id}/messages", headers=headers, json={"content": content}).json()


def test_search_all_terms_case_insensitive(client, workspace, general, auth_headers, other_auth_headers):
    _post(client, auth_headers, general["id"], "Déploiement PROD prévu vendredi")
    _post(client, auth_headers, general["id"], "Déploiement staging")
    _post(client, auth_headers, general["id"], "100% fini_ok")
    url = f"/api/workspaces/{workspace['id']}/search"
    r = client.get(url, headers=other_auth_headers, params={"q": "déploiement prod"}).json()
    assert r["total"] == 1 and r["items"][0]["channel_name"] == "general"
    assert client.get(url, headers=other_auth_headers, params={"q": "Déploiement"}).json()["total"] == 2
    # Wildcards are escaped.
    assert client.get(url, headers=other_auth_headers, params={"q": "%"}).json()["total"] == 1
    assert client.get(url, headers=other_auth_headers, params={"q": "_"}).json()["total"] == 1


def test_search_excludes_unreadable_channels(client, workspace, auth_headers, other_auth_headers):
    secret = client.post(f"/api/workspaces/{workspace['id']}/channels", headers=auth_headers,
                         json={"name": "secret", "kind": "private"}).json()
    _post(client, auth_headers, secret["id"], "mot de passe wifi")
    url = f"/api/workspaces/{workspace['id']}/search"
    assert client.get(url, headers=other_auth_headers, params={"q": "wifi"}).json()["total"] == 0
    assert client.get(url, headers=auth_headers, params={"q": "wifi"}).json()["total"] == 1


def test_search_filters(client, workspace, general, auth_headers, other_auth_headers):
    _post(client, auth_headers, general["id"], "budget Alice")
    _post(client, other_auth_headers, general["id"], "budget Bob")
    bob = client.get("/api/auth/me", headers=other_auth_headers).json()
    url = f"/api/workspaces/{workspace['id']}/search"
    r = client.get(url, headers=auth_headers, params={"q": "budget", "author_id": bob["id"]}).json()
    assert [h["message"]["content"] for h in r["items"]] == ["budget Bob"]
    r = client.get(url, headers=auth_headers, params={"q": "budget", "date_to": "2000-01-01T00:00:00Z"}).json()
    assert r["total"] == 0


def test_search_fts_accents_prefix_and_safety(client, workspace, general, auth_headers, other_auth_headers):
    _post(client, auth_headers, general["id"], "Réunion d'équipe demain")
    _post(client, auth_headers, general["id"], "Rien à voir")
    url = f"/api/workspaces/{workspace['id']}/search"

    def total(q):
        r = client.get(url, headers=other_auth_headers, params={"q": q})
        assert r.status_code == 200, r.text
        return r.json()["total"]

    assert total("equipe") == 1          # accent-insensitive
    assert total("REUN") == 1            # word prefix
    assert total("équipe rien") == 0     # every term must match
    # FTS operators in user input are treated as plain text, never as syntax.
    assert total('equipe OR rien') == 0
    assert total('"equipe') == 1
    assert total("content:rien") == 0
    assert total("NEAR(") == 0
    # Edits are re-indexed by the triggers.
    msg = client.get(f"/api/channels/{general['id']}/messages", headers=auth_headers).json()["items"][-1]
    client.patch(f"/api/messages/{msg['id']}", headers=auth_headers, json={"content": "Totalement différent"})
    assert total("rien") == 0 and total("totalement") == 1
