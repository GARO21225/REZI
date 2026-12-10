// Modèles des modules professionnels (organisations, CRM, transactions).
// Les noms de champs reprennent exactement les réponses du backend
// (backend/modules/*/routes.py) ; test/contrat_api_test.dart les vérifie.

DateTime? _date(dynamic v) => v == null ? null : DateTime.tryParse(v.toString())?.toLocal();
int? _int(dynamic v) => v == null ? null : (v as num).toInt();

/// GET /api/organisations/ — organisations dont l'utilisateur est membre actif.
class Organisation {
  final int id;
  final String nom;
  final String type;
  final String? ville;
  final String? monRole;

  Organisation({required this.id, required this.nom, required this.type, this.ville, this.monRole});

  factory Organisation.fromJson(Map<String, dynamic> j) => Organisation(
        id: _int(j['id'])!,
        nom: j['nom'] ?? '',
        type: j['type'] ?? '',
        ville: j['ville'],
        monRole: j['mon_role'],
      );

  /// Rôles qui peuvent écrire dans le CRM (le rôle « lecteur » ne fait que consulter).
  bool get peutEcrire => monRole != null && monRole != 'lecteur';
}

/// GET /api/crm/{org}/clients
class ClientCrm {
  final int id;
  final List<String> types;
  final String? nom;
  final String? prenom;
  final String? raisonSociale;
  final String? telephone;
  final String? email;
  final String? ville;

  ClientCrm(
      {required this.id,
      required this.types,
      this.nom,
      this.prenom,
      this.raisonSociale,
      this.telephone,
      this.email,
      this.ville});

  factory ClientCrm.fromJson(Map<String, dynamic> j) => ClientCrm(
        id: _int(j['id'])!,
        types: ((j['types'] as List?) ?? const []).map((e) => e.toString()).toList(),
        nom: j['nom'],
        prenom: j['prenom'],
        raisonSociale: j['raison_sociale'],
        telephone: j['telephone'],
        email: j['email'],
        ville: j['ville'],
      );

  String get nomAffiche {
    final personne = [prenom, nom].where((s) => s != null && s.isNotEmpty).join(' ');
    return personne.isNotEmpty ? personne : (raisonSociale ?? 'Client $id');
  }
}

/// GET /api/crm/{org}/leads
class Prospect {
  final int id;
  final int clientId;
  final int? bienId;
  final String statut;
  final String? source;
  final String? message;
  final DateTime? creeLe;

  Prospect(
      {required this.id,
      required this.clientId,
      this.bienId,
      required this.statut,
      this.source,
      this.message,
      this.creeLe});

  factory Prospect.fromJson(Map<String, dynamic> j) => Prospect(
        id: _int(j['id'])!,
        clientId: _int(j['client_id'])!,
        bienId: _int(j['bien_id']),
        statut: j['statut'] ?? 'nouveau',
        source: j['source'],
        message: j['message'],
        creeLe: _date(j['created_at']),
      );
}

/// GET /api/crm/{org}/rendez-vous
class RendezVous {
  final int id;
  final int clientId;
  final String type;
  final DateTime debut;
  final DateTime? fin;
  final String? lieu;
  final int? bienId;
  final String statut;
  final String? compteRendu;
  final String? interetClient;

  RendezVous(
      {required this.id,
      required this.clientId,
      required this.type,
      required this.debut,
      this.fin,
      this.lieu,
      this.bienId,
      required this.statut,
      this.compteRendu,
      this.interetClient});

  factory RendezVous.fromJson(Map<String, dynamic> j) => RendezVous(
        id: _int(j['id'])!,
        clientId: _int(j['client_id'])!,
        type: j['type'] ?? 'visite',
        debut: _date(j['debut'])!,
        fin: _date(j['fin']),
        lieu: j['lieu'],
        bienId: _int(j['bien_id']),
        statut: j['statut'] ?? 'planifie',
        compteRendu: j['compte_rendu'],
        interetClient: j['interet_client'],
      );
}

/// GET /api/transactions/ — dossiers dont l'utilisateur est participant.
class DossierResume {
  final int id;
  final String reference;
  final String statut;
  final int progression;
  final List<String> mesRoles;

  DossierResume(
      {required this.id,
      required this.reference,
      required this.statut,
      required this.progression,
      required this.mesRoles});

  factory DossierResume.fromJson(Map<String, dynamic> j) => DossierResume(
        id: _int(j['id'])!,
        reference: j['reference'] ?? '',
        statut: j['statut'] ?? '',
        progression: _int(j['progression_pct']) ?? 0,
        mesRoles: ((j['mes_roles'] as List?) ?? const []).map((e) => e.toString()).toList(),
      );
}

class EtapeDossier {
  final int ordre;
  final String code;
  final String libelle;
  final String validateur;
  final List<String> documentsRequis;
  final bool facultative;
  final String statut;
  final bool jePeuxValider;
  final DateTime? valideeLe;

  EtapeDossier(
      {required this.ordre,
      required this.code,
      required this.libelle,
      required this.validateur,
      required this.documentsRequis,
      required this.facultative,
      required this.statut,
      required this.jePeuxValider,
      this.valideeLe});

  factory EtapeDossier.fromJson(Map<String, dynamic> j) => EtapeDossier(
        ordre: _int(j['ordre']) ?? 0,
        code: j['code'] ?? '',
        libelle: j['libelle'] ?? '',
        validateur: j['validateur'] ?? '',
        documentsRequis: ((j['documents_requis'] as List?) ?? const []).map((e) => e.toString()).toList(),
        facultative: j['facultative'] == true,
        statut: j['statut'] ?? 'a_venir',
        jePeuxValider: j['je_peux_valider'] == true,
        valideeLe: _date(j['validee_le']),
      );
}

/// GET /api/transactions/{id}
class Dossier {
  final int id;
  final String reference;
  final String statut;
  final double? montant;
  final String? devise;
  final String? bienTitre;
  final List<String> mesRoles;
  final int progression;
  final List<EtapeDossier> etapes;
  final List<({String role, String nom})> participants;
  final List<({String type, String nom})> documents;

  Dossier(
      {required this.id,
      required this.reference,
      required this.statut,
      this.montant,
      this.devise,
      this.bienTitre,
      required this.mesRoles,
      required this.progression,
      required this.etapes,
      required this.participants,
      required this.documents});

  factory Dossier.fromJson(Map<String, dynamic> j) => Dossier(
        id: _int(j['id'])!,
        reference: j['reference'] ?? '',
        statut: j['statut'] ?? '',
        montant: (j['montant'] as num?)?.toDouble(),
        devise: j['devise'],
        bienTitre: (j['bien'] as Map?)?['titre'],
        mesRoles: ((j['mes_roles'] as List?) ?? const []).map((e) => e.toString()).toList(),
        progression: _int(j['progression_pct']) ?? 0,
        etapes:
            ((j['etapes'] as List?) ?? const []).map((e) => EtapeDossier.fromJson(e as Map<String, dynamic>)).toList(),
        participants: ((j['participants'] as List?) ?? const [])
            .map((p) => (role: (p['role'] ?? '').toString(), nom: (p['nom'] ?? '').toString()))
            .toList(),
        documents: ((j['documents'] as List?) ?? const [])
            .map((d) => (type: (d['type'] ?? '').toString(), nom: (d['nom'] ?? '').toString()))
            .toList(),
      );

  EtapeDossier? get etapeEnCours {
    for (final e in etapes) {
      if (e.statut == 'en_cours') return e;
    }
    return null;
  }
}

/// GET /api/transactions/{id}/messages
class MessageDossier {
  final int id;
  final bool systeme;
  final String auteur;
  final String contenu;
  final DateTime? date;

  MessageDossier({required this.id, required this.systeme, required this.auteur, required this.contenu, this.date});

  factory MessageDossier.fromJson(Map<String, dynamic> j) => MessageDossier(
        id: _int(j['id'])!,
        systeme: j['systeme'] == true,
        auteur: j['auteur'] ?? '',
        contenu: j['contenu'] ?? '',
        date: _date(j['date']),
      );
}

/// Libellés affichés pour les codes de l'API.
const libellesRoles = {
  'acheteur': 'Acheteur',
  'vendeur': 'Vendeur',
  'agence': 'Agence',
  'notaire': 'Notaire',
  'geometre': 'Géomètre',
  'expert': 'Expert',
  'banque': 'Banque',
  'observateur': 'Observateur',
  'plateforme': 'REZI',
};
const libellesStatutsLead = {
  'nouveau': 'Nouveau',
  'contacte': 'Contacté',
  'qualifie': 'Qualifié',
  'converti': 'Converti',
  'perdu': 'Perdu',
};
const libellesTypesRdv = {'visite': 'Visite', 'reunion': 'Réunion', 'signature': 'Signature', 'appel': 'Appel'};
const libellesStatutsDossier = {
  'en_cours': 'En cours',
  'finalisee': 'Finalisée',
  'annulee': 'Annulée',
  'suspendue': 'Suspendue',
};

/// GET /api/biens/?mes_biens=true — biens que je gère (avec leurs médias).
class BienPro {
  final int id;
  final String reference;
  final String titre;
  final String statut;
  final String mode;
  final String? ville;
  final bool peutModifier;
  final List<String> photos;

  BienPro({
    required this.id,
    required this.reference,
    required this.titre,
    required this.statut,
    required this.mode,
    this.ville,
    required this.peutModifier,
    required this.photos,
  });

  factory BienPro.fromJson(Map<String, dynamic> j, String Function(String) adresse) => BienPro(
        id: _int(j['id'])!,
        reference: j['reference'] ?? '',
        titre: j['titre'] ?? '',
        statut: j['statut'] ?? '',
        mode: j['mode'] ?? '',
        ville: j['ville'],
        peutModifier: j['peut_modifier'] == true,
        photos: ((j['medias'] as List?) ?? const [])
            .where((m) => m['type'] == 'photo')
            .map((m) => adresse((m['url'] ?? '').toString()))
            .toList(),
      );
}

/// GET /api/location/baux et /api/location/baux/{id}
class Bail {
  final int id;
  final String reference;
  final String? bienTitre;
  final String bailleurNom;
  final String locataireNom;
  final double loyer;
  final double charges;
  final String devise;
  final String statut;
  final double impaye;
  final int enRetard;
  final List<EcheanceLoyer> echeances;

  Bail({
    required this.id,
    required this.reference,
    this.bienTitre,
    required this.bailleurNom,
    required this.locataireNom,
    required this.loyer,
    required this.charges,
    required this.devise,
    required this.statut,
    required this.impaye,
    required this.enRetard,
    this.echeances = const [],
  });

  factory Bail.fromJson(Map<String, dynamic> j) {
    final soldes = j['soldes'] as Map<String, dynamic>?;
    return Bail(
      id: _int(j['id'])!,
      reference: j['reference'] ?? '',
      bienTitre: j['bien_titre'] ?? (j['bien'] as Map?)?['titre'],
      bailleurNom: j['bailleur_nom'] ?? '',
      locataireNom: j['locataire_nom'] ?? '',
      loyer: (j['loyer_mensuel'] as num?)?.toDouble() ?? 0,
      charges: (j['charges_mensuelles'] as num?)?.toDouble() ?? 0,
      devise: j['devise'] ?? 'XOF',
      statut: j['statut'] ?? '',
      impaye: ((soldes?['impaye'] ?? j['impaye']) as num?)?.toDouble() ?? 0,
      enRetard: _int(soldes?['echeances_en_retard'] ?? j['echeances_en_retard']) ?? 0,
      echeances: ((j['echeances'] as List?) ?? const [])
          .map((e) => EcheanceLoyer.fromJson(e as Map<String, dynamic>))
          .toList(),
    );
  }
}

class EcheanceLoyer {
  final int id;
  final DateTime periode;
  final DateTime dateLimite;
  final double montantDu;
  final double montantPaye;
  final double reste;
  final String statut;
  final String? quittanceNumero;

  EcheanceLoyer({
    required this.id,
    required this.periode,
    required this.dateLimite,
    required this.montantDu,
    required this.montantPaye,
    required this.reste,
    required this.statut,
    this.quittanceNumero,
  });

  factory EcheanceLoyer.fromJson(Map<String, dynamic> j) => EcheanceLoyer(
        id: _int(j['id'])!,
        periode: DateTime.parse(j['periode']),
        dateLimite: DateTime.parse(j['date_limite']),
        montantDu: (j['montant_du'] as num).toDouble(),
        montantPaye: (j['montant_paye'] as num).toDouble(),
        reste: (j['reste'] as num).toDouble(),
        statut: j['statut'] ?? 'a_payer',
        quittanceNumero: j['quittance_numero'],
      );
}

const libellesEcheance = {'payee': 'Payée', 'en_retard': 'En retard', 'partielle': 'Partielle', 'a_payer': 'À payer'};

/// Montant affiché : FCFA sans décimales pour le franc CFA.
String montantTexte(double v, String devise) {
  final entier = devise == 'XOF' || devise == 'XAF';
  final s = entier ? v.round().toString() : v.toStringAsFixed(2).replaceAll('.', ',');
  final parts = s.split(',');
  final groupes = parts[0].replaceAllMapped(RegExp(r'\B(?=(\d{3})+(?!\d))'), (_) => ' ');
  return '$groupes${parts.length > 1 ? ',${parts[1]}' : ''} ${entier ? 'FCFA' : devise}';
}
