// Contrat API ↔ Dart pour les modules professionnels : chaque exemple reprend la forme exacte
// d'une réponse de backend/modules/{organisations,crm,transactions}/routes.py.
import 'package:flutter_test/flutter_test.dart';
import 'package:rezi_app/models/pro_models.dart';

void main() {
  test('Organisation (GET /api/organisations/)', () {
    final o = Organisation.fromJson({
      'id': 3,
      'nom': 'Agence Plateau',
      'type': 'agence',
      'rccm': null,
      'email': null,
      'telephone': null,
      'adresse': null,
      'ville': 'Abidjan',
      'logo_url': null,
      'actif': true,
      'mon_role': 'lecteur',
    });
    expect(o.nom, 'Agence Plateau');
    expect(o.peutEcrire, isFalse);
    expect(Organisation.fromJson({'id': 1, 'nom': 'A', 'type': 'agence', 'mon_role': 'agent'}).peutEcrire, isTrue);
  });

  test('Client et prospect (GET /api/crm/{org}/clients, /leads)', () {
    final c = ClientCrm.fromJson({
      'id': 9,
      'organisation_id': 3,
      'types': ['prospect'],
      'nom': 'Kouassi',
      'prenom': 'Aya',
      'raison_sociale': null,
      'email': null,
      'telephone': '+2250700000000',
      'whatsapp': null,
      'ville': null,
      'source': 'terrain',
      'agent_id': 4,
      'notes': null,
      'consentement_contact': true,
      'user_id': null,
      'created_at': '2026-12-08T10:00:00Z',
    });
    expect(c.nomAffiche, 'Aya Kouassi');
    expect(
        ClientCrm.fromJson({
          'id': 1,
          'types': ['acheteur'],
          'raison_sociale': 'SCI Lagune'
        }).nomAffiche,
        'SCI Lagune');
    final l = Prospect.fromJson({
      'id': 5,
      'client_id': 9,
      'bien_id': null,
      'agent_id': 4,
      'source': 'terrain',
      'message': 'F4 Cocody',
      'besoin': null,
      'organisation_id': 3,
      'statut': 'nouveau',
      'motif_perte': null,
      'created_at': '2026-12-08T10:00:00Z',
    });
    expect(l.clientId, 9);
    expect(l.statut, 'nouveau');
    expect(l.creeLe, isNotNull);
  });

  test('Rendez-vous (GET /api/crm/{org}/rendez-vous)', () {
    final r = RendezVous.fromJson({
      'id': 2,
      'client_id': 9,
      'type': 'visite',
      'debut': '2026-12-10T09:00:00Z',
      'fin': '2026-12-10T10:00:00Z',
      'lieu': 'Cocody',
      'bien_id': 12,
      'opportunite_id': null,
      'agent_id': 4,
      'statut': 'planifie',
      'compte_rendu': null,
      'interet_client': null,
    });
    expect(r.debut.toUtc().hour, 9);
    expect(r.bienId, 12);
  });

  test('Dossiers (GET /api/transactions/ et /api/transactions/{id})', () {
    final resume = DossierResume.fromJson({
      'id': 1,
      'reference': 'TX-2026-000001',
      'bien_id': 12,
      'statut': 'en_cours',
      'progression_pct': 23,
      'mes_roles': ['acheteur']
    });
    expect(resume.progression, 23);
    final d = Dossier.fromJson({
      'id': 1,
      'reference': 'TX-2026-000001',
      'statut': 'en_cours',
      'montant': 45000000.0,
      'devise': 'XOF',
      'bien': {'id': 12, 'reference': 'RZ-2026-000012', 'titre': 'Villa Riviera'},
      'mes_roles': ['acheteur'],
      'progression_pct': 8,
      'etapes': [
        {
          'id': 1,
          'ordre': 1,
          'code': 'prise_contact',
          'libelle': 'Prise de contact',
          'validateur': 'agence',
          'documents_requis': [],
          'facultative': false,
          'statut': 'validee',
          'echeance': null,
          'validee_le': '2026-12-08T10:00:00Z',
          'commentaire': null,
          'je_peux_valider': false
        },
        {
          'id': 2,
          'ordre': 2,
          'code': 'verification_titre',
          'libelle': 'Vérification du titre',
          'validateur': 'notaire',
          'documents_requis': ['titre_foncier'],
          'facultative': false,
          'statut': 'en_cours',
          'echeance': null,
          'validee_le': null,
          'commentaire': null,
          'je_peux_valider': false
        },
      ],
      'participants': [
        {'id': 1, 'role': 'acheteur', 'user_id': 2, 'nom': 'Aya Kouassi', 'organisation_id': null}
      ],
      'documents': [
        {
          'id': 1,
          'type': 'titre_foncier',
          'nom': 'tf.pdf',
          'etape_code': null,
          'taille': 1000,
          'roles_autorises': [],
          'created_at': '2026-12-08T10:00:00Z'
        }
      ],
      'taches': [],
    });
    expect(d.montant, 45000000);
    expect(d.bienTitre, 'Villa Riviera');
    expect(d.etapeEnCours?.documentsRequis, ['titre_foncier']);
    expect(d.participants.single.nom, 'Aya Kouassi');
    expect(d.documents.single.type, 'titre_foncier');
  });

  test('Messages de dossier (GET /api/transactions/{id}/messages)', () {
    final m = MessageDossier.fromJson({
      'id': 1,
      'systeme': true,
      'auteur_id': null,
      'auteur': 'REZI',
      'contenu': 'Étape validée',
      'date': '2026-12-08T10:00:00Z'
    });
    expect(m.systeme, isTrue);
    expect(m.auteur, 'REZI');
  });
}
