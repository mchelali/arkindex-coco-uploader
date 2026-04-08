from arkindex import ArkindexClient


class ArkindexUploader:
    def __init__(self, api_url, token):
        self.client = ArkindexClient(base_url=api_url, token=token)
        self.verify_connection()

    def verify_connection(self):
        try:
            user = self.client.request("RetrieveUser")
            print(f"✅ Connecté à Arkindex : {user['email']}")
        except Exception as e:
            print(f"❌ Erreur de connexion : {e}")
            exit(-1)

    def list_folders(self, corpus_id):
        """Liste les dossiers du projet (corpus)."""
        return self.client.paginate("ListElements", corpus=corpus_id, type="folder")

    def list_images_in_folder(self, folder_id):
        """Liste les images (pages) d'un dossier spécifique."""
        return self.client.paginate("ListElementChildren", id=folder_id, type="page")

    def upload_annotation(self, page_id, polygon, text, corpus_id, type_slug):
        """
        Crée un sous-élément du type spécifié (ex: text_line, word, surface)
        avec son polygone et sa transcription.
        """
        try:
            # 1. Nettoyage des points
            clean_poly = [[float(p[0]), float(p[1])] for p in polygon]

            # 2. Création de l'élément enfant (géométrie)
            # Le 'type' est maintenant dynamique (issu du JSON COCO)
            new_element = self.client.request(
                "CreateElement",
                body={
                    "parent": page_id,
                    "corpus": corpus_id,
                    "type": type_slug,
                    "name": text[:50] or f"Annotation {type_slug}",
                    "polygon": clean_poly,
                },
            )

            # 3. Ajout de la transcription au sous-élément
            if text:
                self.client.request(
                    "CreateTranscription",
                    id=new_element["id"],
                    body={"text": text, "confidence": 1.0},
                )
            return True

        except Exception as e:
            print(f"   ⚠️ Erreur Arkindex ({type_slug}) : {e}")
            return False

    def get_allowed_types(self, corpus_id):
        """Récupère la liste des slugs de types d'éléments valides pour ce corpus."""
        try:
            corpus = self.client.request("RetrieveCorpus", id=corpus_id)
            # On extrait uniquement les slugs des types d'éléments
            allowed_slugs = {t["slug"] for t in corpus["types"]}
            return allowed_slugs
        except Exception as e:
            print(f"❌ Impossible de récupérer les types du corpus : {e}")
            return set()
