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

    @staticmethod
    def normalize_polygon(polygon):
        """Normalise un polygone dans le format entier attendu par Arkindex."""
        if not isinstance(polygon, list):
            return []
        try:
            normalized = [
                [round(float(point[0])), round(float(point[1]))]
                for point in polygon
            ]
            # Arkindex ferme les polygones dans ses réponses en répétant le
            # premier sommet. Les exports COCO ne le font pas toujours.
            if len(normalized) > 1 and normalized[-1] == normalized[0]:
                normalized.pop()
            return normalized
        except (IndexError, KeyError, TypeError, ValueError):
            return []

    def delete_annotations_with_polygon(self, page_id, polygon):
        """Supprime les enfants de la page possédant exactement ce polygone."""
        elements = self.list_annotations_on_image(page_id)
        return self.delete_matching_annotations(page_id, polygon, elements)

    def list_annotations_on_image(self, page_id):
        """Charge une seule fois les annotations actuellement présentes sur une image."""
        return list(self.client.paginate("ListElementChildren", id=page_id))

    @staticmethod
    def get_element_polygon(element):
        """Extrait le polygone d'un élément tel que renvoyé par Arkindex."""
        polygon = element.get("polygon")
        if polygon is None and isinstance(element.get("zone"), dict):
            polygon = element["zone"].get("polygon")
        return polygon

    @classmethod
    def polygon_signature(cls, polygon):
        """Crée une signature indépendante du sens et du sommet de départ."""
        points = [tuple(point) for point in cls.normalize_polygon(polygon)]
        if not points:
            return ()
        rotations = []
        for ordered_points in (points, list(reversed(points))):
            rotations.extend(
                tuple(ordered_points[index:] + ordered_points[:index])
                for index in range(len(ordered_points))
            )
        return min(rotations)

    def delete_matching_annotations(self, page_id, polygon, existing_annotations):
        """Supprime du web toutes les occurrences du même polygone."""
        deleted = 0
        matching_elements = [
            element
            for element in existing_annotations
            if self.polygon_signature(self.get_element_polygon(element))
            == self.polygon_signature(polygon)
        ]
        for element in matching_elements:
            self.client.request("DestroyElement", id=element["id"])
            # Le cache est partagé par tous les uploads de cette image.
            existing_annotations.remove(element)
            deleted += 1
        return deleted

    def upload_annotation(
        self,
        page_id,
        polygon,
        text,
        corpus_id,
        type_slug,
        source=None,
        existing_annotations=None,
    ):
        """
        Crée un sous-élément du type spécifié (ex: text_line, word, surface)
        avec son polygone et sa transcription.
        """
        try:
            # 1. Nettoyage des points
            # Les coordonnées COCO peuvent être des nombres décimaux, mais le
            # schéma Arkindex attend strictement des entiers pour les polygones.
            clean_poly = self.normalize_polygon(polygon)

            # Un import relancé remplace l'annotation qui occupe exactement la
            # même géométrie, transcription comprise avec l'ancien élément.
            if existing_annotations is None:
                existing_annotations = self.list_annotations_on_image(page_id)
            deleted = self.delete_matching_annotations(
                page_id, clean_poly, existing_annotations
            )
            if deleted:
                print(f"   ♻️  {deleted} annotation(s) existante(s) remplacée(s)")

            # 2. Création de l'élément enfant (géométrie)
            # Le 'type' est maintenant dynamique (issu du JSON COCO)
            if source:
                element_name = f"{source} - {text}" if text else source
            else:
                element_name = text or f"Annotation {type_slug}"

            new_element = self.client.request(
                "CreateElement",
                body={
                    "parent": page_id,
                    "corpus": corpus_id,
                    "type": type_slug,
                    # L'UUID est généré par Arkindex ; la source est donc
                    # conservée dans le nom visible de l'élément.
                    "name": element_name[:50],
                    "polygon": clean_poly,
                },
            )

            # Maintient le cache cohérent si le fichier COCO contient lui-même
            # deux fois la même géométrie.
            existing_annotations.append(
                {"id": new_element["id"], "polygon": clean_poly}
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

    def create_element_type(self, corpus_id, slug):
        """Crée dans le corpus un type d'élément qui n'a pas d'équivalent connu."""
        try:
            self.client.request(
                "CreateElementType",
                body={
                    "slug": slug,
                    "display_name": slug.replace("_", " ").title(),
                    "folder": False,
                    # Arkindex attend six caractères hexadécimaux, sans préfixe "#".
                    "color": "808080",
                    "corpus": corpus_id,
                },
            )
            print(f"   ✅ Type créé : {slug}")
            return True
        except Exception as e:
            print(f"   ⚠️ Impossible de créer le type {slug} : {e}")
            return False
