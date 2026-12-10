// Contrat entre l'API REZI et les modèles Dart : chaque exemple reprend la forme exacte
// d'une réponse du backend (voir backend/routers/*.py). Si un nom de champ change d'un
// côté, ce test échoue au lieu d'afficher silencieusement 0 FCFA ou une liste vide.
import 'package:flutter_test/flutter_test.dart';
import 'package:rezi_app/models/residence.dart';
import 'package:rezi_app/models/extra_models.dart';

void main() {
  test('Résidence (GET /api/residences/{id})', () {
    final r = Residence.fromJson({
      'id': 7, 'titre': 'Studio Cocody', 'description': 'Calme', 'adresse': 'Cocody', 'ville': 'Abidjan',
      'latitude': 5.35, 'longitude': -3.98, 'type_logement': 'studio', 'prix_par_nuit': 15000.0,
      'photo_facade_url': '/uploads/photos/a.png', 'photos_supplementaires': ['/uploads/photos/b.png'],
      'disponible': true, 'note_moyenne': 4.5, 'nb_avis': 2,
      'type': 'studio', 'prix': 15000.0, 'photos': ['/uploads/photos/a.png', '/uploads/photos/b.png'], 'note': 4.5,
    });
    expect(r.id, '7');
    expect(r.prix, 15000);
    expect(r.type, 'studio');
    expect(r.photos.length, 2);
    expect(r.note, 4.5);
  });

  test('Réservation (POST /api/reservations/)', () {
    final r = Reservation.fromJson({
      'id': 3, 'usager_id': 2, 'residence_id': 7, 'date_debut': '2030-01-10 00:00:00',
      'date_fin': '2030-01-12 00:00:00', 'nb_personnes': 1, 'prix_total': 30000.0, 'montant': 30000.0,
      'statut': 'en_attente', 'residence_titre': 'Studio Cocody',
    });
    expect(r.montant, 30000);
    expect(r.residenceTitre, 'Studio Cocody');
    expect(r.dateFin.difference(r.dateDebut).inDays, 2);
  });

  test('Avis (GET /api/residences/{id}/avis)', () {
    final a = Avis.fromJson({
      'id': 1, 'auteur': 'Yao K.', 'initiales': 'YK', 'date': '2026-12-07T10:00:00+00:00',
      'note': 4.0, 'texte': 'Très bien', 'commentaire': 'Très bien', 'verifie': true,
    });
    expect(a.note, 4);
    expect(a.commentaire, 'Très bien');
    expect(a.date.year, 2026);
  });

  test('Conversation (GET /api/messages/conversations)', () {
    final c = Conversation.fromJson({
      'id': 4,
      'other_user': {'id': 2, 'nom': 'Kone', 'prenom': 'Awa', 'initiales': 'AK', 'online': false},
      'residence_titre': 'Villa', 'dernier_message': 'Bonjour',
      'derniere_activite': '2026-12-07T10:00:00', 'non_lus': 3,
    });
    expect(c.autreUtilisateur, 'Awa Kone');
    expect(c.dernierMessageDate, isNotNull);
    expect(c.nonLus, 3);
  });

  test('Message (GET /api/messages/conversations/{id}/messages et WebSocket)', () {
    final m = ChatMessage.fromJson({
      'type': 'message', 'id': 9, 'conversation_id': 4, 'sender_id': 2, 'contenu': 'Salut',
      'created_at': '2026-12-07T10:00:00', 'lu': false,
    });
    expect(m.expediteurId, '2');
    expect(m.contenu, 'Salut');
  });
}
