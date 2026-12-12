import '../services/api_service.dart' show urlAbsolue;

/// Logement tel que renvoyé par /api/residences (mêmes champs que le site).
class Residence {
  final String id;
  final String titre;
  final String type; // studio, appartement, villa...
  final double prix;
  final String devise;
  final double latitude;
  final double longitude;
  final List<String> photos;
  final bool disponible;
  final double? note;
  final int nbAvis;
  final String? adresse;
  final String? ville;
  final String? quartier;
  final String? description;
  final int capacite;
  final int nbChambres;
  final List<String> equipements;
  // Séjour (réglé par l'hôte)
  final bool reservationInstantanee;
  final double fraisMenage;
  final int sejourMinNuits;
  final int reductionSemainePct;
  final int reductionMoisPct;
  final String? conditionsAnnulation;
  final String heureArrivee;
  final String heureDepart;
  final String? regles;
  final String? proprietaireId;

  Residence({
    required this.id,
    required this.titre,
    required this.type,
    required this.prix,
    required this.latitude,
    required this.longitude,
    required this.photos,
    required this.disponible,
    this.devise = 'XOF',
    this.note,
    this.nbAvis = 0,
    this.adresse,
    this.ville,
    this.quartier,
    this.description,
    this.capacite = 1,
    this.nbChambres = 0,
    this.equipements = const [],
    this.reservationInstantanee = false,
    this.fraisMenage = 0,
    this.sejourMinNuits = 1,
    this.reductionSemainePct = 0,
    this.reductionMoisPct = 0,
    this.conditionsAnnulation,
    this.heureArrivee = '14:00',
    this.heureDepart = '11:00',
    this.regles,
    this.proprietaireId,
  });

  /// « Quartier, ville » si connus.
  String get lieu => [quartier, ville].whereType<String>().where((s) => s.isNotEmpty).toSet().join(', ');

  factory Residence.fromJson(Map<String, dynamic> json) {
    double nb(dynamic v) => v == null ? 0 : (v is num ? v.toDouble() : double.tryParse(v.toString()) ?? 0);
    return Residence(
      id: json['id'].toString(),
      titre: json['titre'] ?? json['name'] ?? '',
      type: json['type'] ?? json['type_logement'] ?? '',
      prix: nb(json['prix'] ?? json['prix_par_nuit'] ?? json['price']),
      devise: json['devise'] ?? 'XOF',
      latitude: nb(json['latitude'] ?? json['lat']),
      longitude: nb(json['longitude'] ?? json['lng']),
      photos: (json['photos'] as List?)?.map((e) => urlAbsolue(e.toString())).toList() ?? [],
      disponible: json['disponible'] ?? true,
      note: json['note'] != null ? nb(json['note']) : null,
      nbAvis: (json['nb_avis'] as num?)?.toInt() ?? 0,
      adresse: json['adresse'],
      ville: json['ville'],
      quartier: json['quartier'],
      description: json['description'],
      capacite: (json['capacite'] as num?)?.toInt() ?? 1,
      nbChambres: (json['nb_chambres'] as num?)?.toInt() ?? 0,
      equipements: (json['equipements'] as List?)?.map((e) => e.toString()).toList() ?? const [],
      reservationInstantanee: json['reservation_instantanee'] == true,
      fraisMenage: nb(json['frais_menage']),
      sejourMinNuits: (json['sejour_min_nuits'] as num?)?.toInt() ?? 1,
      reductionSemainePct: (json['reduction_semaine_pct'] as num?)?.toInt() ?? 0,
      reductionMoisPct: (json['reduction_mois_pct'] as num?)?.toInt() ?? 0,
      conditionsAnnulation: json['conditions_annulation'],
      heureArrivee: json['heure_arrivee'] ?? '14:00',
      heureDepart: json['heure_depart'] ?? '11:00',
      regles: json['regles'],
      proprietaireId: json['proprietaire_id']?.toString(),
    );
  }
}

/// Détail du prix calculé PAR LE SERVEUR (même calcul que la réservation).
class Devis {
  final int nuits;
  final double prixParNuit, sousTotal, reduction, fraisMenage, total;
  final int reductionPct;
  final String? reductionLibelle;
  final bool disponible, instantanee;
  final String devise;
  Devis.fromJson(Map<String, dynamic> j)
      : nuits = (j['nuits'] as num).toInt(),
        prixParNuit = (j['prix_par_nuit'] as num).toDouble(),
        sousTotal = (j['sous_total'] as num).toDouble(),
        reduction = (j['reduction'] as num).toDouble(),
        reductionPct = (j['reduction_pct'] as num?)?.toInt() ?? 0,
        reductionLibelle = j['reduction_libelle'],
        fraisMenage = (j['frais_menage'] as num).toDouble(),
        total = (j['total'] as num).toDouble(),
        devise = j['devise'] ?? 'XOF',
        disponible = j['disponible'] != false,
        instantanee = j['reservation_instantanee'] == true;
}

/// Lieu trouvé par /api/sig/recherche (quartier, commune, ville, infrastructure).
class LieuRecherche {
  final String nom, type;
  final String? categorie;
  final double lat, lng;
  final int nbLogements;
  LieuRecherche.fromJson(Map<String, dynamic> j)
      : nom = j['nom'] ?? '',
        type = j['type'] ?? 'poi',
        categorie = j['categorie'],
        lat = (j['lat'] as num).toDouble(),
        lng = (j['lng'] as num).toDouble(),
        nbLogements = (j['nb_logements'] as num?)?.toInt() ?? 0;

  /// Rayon de recherche des logements autour du lieu (comme sur le site).
  double get rayonKm => (type == 'ville' || type == 'commune') ? 12 : (type == 'quartier' ? 4 : 2);
}
