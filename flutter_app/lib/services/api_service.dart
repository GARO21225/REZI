import 'dart:convert';
import 'dart:typed_data';
import 'package:http/http.dart' as http;
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import '../models/residence.dart';
import '../models/extra_models.dart';
import '../models/pro_models.dart';

/// Adresse complète d'un fichier servi par l'API (« /uploads/photos/x.jpg » →
/// « https://serveur:8081/uploads/photos/x.jpg »). Indispensable dans l'app installée
/// (Android / iOS), qui n'a pas d'origine de page pour résoudre un chemin relatif.
String urlAbsolue(String url) {
  if (url.isEmpty || url.startsWith('http://') || url.startsWith('https://')) return url;
  final base = Uri.tryParse(ApiService.baseUrl);
  if (base == null || !base.hasScheme) return url; // API sur la même origine (Flutter web)
  final chemin = Uri.parse(url.startsWith('/') ? url : '/$url');
  return Uri(
          scheme: base.scheme,
          host: base.host,
          port: base.hasPort ? base.port : null,
          path: chemin.path,
          query: chemin.hasQuery ? chemin.query : null)
      .toString();
}

/// Client HTTP vers le backend FastAPI existant (docker-compose: rezi_backend).
/// En prod (Hetzner), l'API tourne derrière le même nginx que le site, port 8081.
/// Ajuste [baseUrl] selon l'environnement (--dart-define=API_BASE_URL=...).
class ApiService {
  static const String baseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'https://204.168.229.74:8081/api',
  );

  final _storage = const FlutterSecureStorage();

  Future<String?> get _token async => _storage.read(key: 'jwt_token');

  /// Identifiant de l'utilisateur connecté, lu dans le jeton (champ « sub »).
  Future<String?> get userId async {
    final token = await _token;
    if (token == null) return null;
    final parts = token.split('.');
    if (parts.length != 3) return null;
    try {
      final payload = jsonDecode(utf8.decode(base64Url.decode(base64Url.normalize(parts[1]))));
      return payload['sub']?.toString();
    } catch (_) {
      return null;
    }
  }

  Map<String, String> _headers(String? token) => {
        'Content-Type': 'application/json',
        if (token != null) 'Authorization': 'Bearer $token',
      };

  static String jour(DateTime d) =>
      '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';

  /// Logements : avec des dates, seuls ceux qui sont LIBRES sur toute la période (vérifié par le serveur :
  /// réservations, dates bloquées par l'hôte, calendriers d'autres plateformes, séjour minimum).
  Future<List<Residence>> fetchResidences({
    String? type,
    double? prixMax,
    double? lat,
    double? lng,
    double? rayonKm,
    DateTime? dateDebut,
    DateTime? dateFin,
    int? voyageurs,
    String? tri,
  }) async {
    final qp = <String, String>{
      if (type != null) 'type': type,
      if (prixMax != null) 'prix_max': prixMax.toString(),
      if (lat != null) 'lat': lat.toString(),
      if (lng != null) 'lng': lng.toString(),
      if (rayonKm != null) 'rayon_km': rayonKm.toString(),
      if (dateDebut != null && dateFin != null) 'date_debut': jour(dateDebut),
      if (dateDebut != null && dateFin != null) 'date_fin': jour(dateFin),
      if (voyageurs != null && voyageurs > 0) 'voyageurs': voyageurs.toString(),
      if (tri != null) 'tri': tri,
      'limit': '300',
    };
    // Slash final obligatoire : sans lui, FastAPI répond 307 et son Location
    // ne réinclut pas le port 8081, ce qui casse le fetch depuis le navigateur.
    final uri = Uri.parse('$baseUrl/residences/').replace(queryParameters: qp);
    final res = await http.get(uri, headers: _headers(await _token));
    if (res.statusCode != 200) {
      throw Exception('Erreur chargement résidences (${res.statusCode})');
    }
    final data = jsonDecode(utf8.decode(res.bodyBytes)) as List;
    return data.map((e) => Residence.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<Residence> fetchResidence(String id) async {
    final res = await http.get(
      Uri.parse('$baseUrl/residences/$id'),
      headers: _headers(await _token),
    );
    if (res.statusCode != 200) {
      throw Exception('Résidence introuvable (${res.statusCode})');
    }
    return Residence.fromJson(jsonDecode(utf8.decode(res.bodyBytes)));
  }

  Future<String> login(String email, String password) async {
    // Le backend attend un formulaire OAuth2 standard (champ "username", pas "email").
    final res = await http.post(
      Uri.parse('$baseUrl/auth/login'),
      headers: {'Content-Type': 'application/x-www-form-urlencoded'},
      body: {'username': email, 'password': password},
    );
    if (res.statusCode != 200) {
      throw Exception('Identifiants invalides');
    }
    final data = jsonDecode(res.body);
    final token = data['access_token'] as String;
    await _storage.write(key: 'jwt_token', value: token);
    return token;
  }

  /// Identifiants publics Google / Apple configurés sur le serveur (null = bouton masqué).
  Future<Map<String, String?>> fournisseursConnexion() async {
    final res = await http.get(Uri.parse('$baseUrl/auth/fournisseurs'));
    if (res.statusCode != 200) return {'google': null, 'apple': null};
    final data = jsonDecode(res.body) as Map<String, dynamic>;
    return {'google': data['google'] as String?, 'apple': data['apple'] as String?};
  }

  /// Connexion / inscription avec Google ou Apple : le jeton d'identité signé par le
  /// fournisseur est vérifié par le serveur REZI, qui renvoie notre propre jeton de session.
  Future<String> socialLogin(String fournisseur, String idToken, {String? prenom, String? nom}) async {
    final res = await http.post(
      Uri.parse('$baseUrl/auth/$fournisseur'),
      headers: {'Content-Type': 'application/x-www-form-urlencoded'},
      body: {
        'id_token': idToken,
        if (prenom != null && prenom.isNotEmpty) 'prenom': prenom,
        if (nom != null && nom.isNotEmpty) 'nom': nom,
      },
    );
    if (res.statusCode != 200) {
      final data = jsonDecode(res.body);
      throw Exception(data['detail'] ?? 'Connexion sociale échouée');
    }
    final data = jsonDecode(res.body);
    final token = data['access_token'] as String;
    await _storage.write(key: 'jwt_token', value: token);
    return token;
  }

  Future<void> logout() => _storage.delete(key: 'jwt_token');

  // ── Inscription (avec vérification OTP par email) ──
  Future<void> demanderOtpInscription({
    required String email,
    required String motDePasse,
    required String nom,
    required String prenom,
    String telephone = '',
  }) async {
    final req = http.MultipartRequest('POST', Uri.parse('$baseUrl/auth/register/request-otp'))
      ..fields['email'] = email
      ..fields['mot_de_passe'] = motDePasse
      ..fields['nom'] = nom
      ..fields['prenom'] = prenom
      ..fields['role'] = 'usager'
      ..fields['telephone'] = telephone;
    final streamed = await req.send();
    final res = await http.Response.fromStream(streamed);
    if (res.statusCode != 200) {
      final data = jsonDecode(res.body);
      throw Exception(data['detail'] ?? 'Erreur lors de la demande de code');
    }
  }

  Future<String> verifierOtpInscription(String email, String code) async {
    final req = http.MultipartRequest('POST', Uri.parse('$baseUrl/auth/register/verify-otp'))
      ..fields['email'] = email
      ..fields['code'] = code;
    final streamed = await req.send();
    final res = await http.Response.fromStream(streamed);
    if (res.statusCode != 200) {
      final data = jsonDecode(res.body);
      throw Exception(data['detail'] ?? 'Code incorrect');
    }
    final data = jsonDecode(res.body);
    final token = data['access_token'] as String;
    await _storage.write(key: 'jwt_token', value: token);
    return token;
  }

  // ── Mot de passe ──
  /// Étape 1 : envoie un code par email (le mot de passe actuel ne change pas).
  Future<void> motDePasseOublie(String email) async {
    final res = await http.post(
      Uri.parse('$baseUrl/auth/forgot-password'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'email': email}),
    );
    if (res.statusCode != 200) throw Exception('Erreur lors de l\'envoi du code de réinitialisation');
  }

  /// Étape 2 : code reçu + nouveau mot de passe.
  Future<void> reinitialiserMotDePasse(String email, String code, String nouveau) async {
    final res = await http.post(
      Uri.parse('$baseUrl/auth/reset-password'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'email': email, 'code': code, 'nouveau_mot_de_passe': nouveau}),
    );
    if (res.statusCode != 200) {
      final data = jsonDecode(utf8.decode(res.bodyBytes));
      throw Exception(data['detail'] is String ? data['detail'] : 'Code invalide');
    }
  }

  Future<void> changerMotDePasse(String ancien, String nouveau) async {
    final res = await http.post(
      Uri.parse('$baseUrl/auth/change-password'),
      headers: _headers(await _token),
      body: jsonEncode({'ancien_mot_de_passe': ancien, 'nouveau_mot_de_passe': nouveau}),
    );
    if (res.statusCode != 200) throw Exception('Erreur lors du changement de mot de passe');
    // Le serveur ferme les autres sessions et renvoie un nouveau jeton pour cet appareil.
    final data = jsonDecode(utf8.decode(res.bodyBytes));
    if (data['access_token'] is String) {
      await _storage.write(key: 'jwt_token', value: data['access_token'] as String);
    }
  }

  // ── Espace propriétaire ──
  Future<void> demandeProprietaire() async {
    final res = await http.post(
      Uri.parse('$baseUrl/users/demande-proprietaire'),
      headers: _headers(await _token),
    );
    if (res.statusCode != 200) throw Exception('Erreur lors de la demande');
  }

  /// [photos] : paires (nomFichier, bytes) — cross-plateforme (web + mobile),
  /// contrairement à MultipartFile.fromPath qui échoue sur Flutter Web.
  Future<Residence> creerResidence(
    Map<String, String> champs,
    List<(String, Uint8List)> photos,
  ) async {
    if (photos.isEmpty) throw Exception('Ajoutez au moins une photo (la première sert de photo de façade).');
    // L'API exige des coordonnées GPS : on géolocalise l'adresse saisie.
    final lieux = await suggestionsAdresse(champs['adresse'] ?? '');
    if (lieux.isEmpty) throw Exception('Adresse introuvable : précisez le quartier et la ville.');
    final req = http.MultipartRequest('POST', Uri.parse('$baseUrl/residences/'));
    final token = await _token;
    if (token != null) req.headers['Authorization'] = 'Bearer $token';
    req.fields.addAll({
      'titre': champs['titre'] ?? '',
      'type_logement': (champs['type'] ?? '').isEmpty ? 'appartement' : champs['type']!,
      'prix_par_nuit': champs['prix'] ?? '',
      'adresse': champs['adresse'] ?? '',
      'ville': (lieux.first['ville'] ?? '').toString().isEmpty ? 'Abidjan' : lieux.first['ville'].toString(),
      'description': champs['description'] ?? '',
      'latitude': lieux.first['latitude'].toString(),
      'longitude': lieux.first['longitude'].toString(),
    });
    final (premierNom, premiers) = photos.first;
    req.files.add(http.MultipartFile.fromBytes('photo_facade', premiers, filename: premierNom));
    for (final (nom, bytes) in photos.skip(1)) {
      req.files.add(http.MultipartFile.fromBytes('photos_supplementaires', bytes, filename: nom));
    }
    final streamed = await req.send();
    final res = await http.Response.fromStream(streamed);
    if (res.statusCode != 200 && res.statusCode != 201) {
      final data = jsonDecode(utf8.decode(res.bodyBytes));
      throw Exception(data['detail'] is String ? data['detail'] : 'Erreur création résidence (${res.statusCode})');
    }
    return Residence.fromJson(jsonDecode(utf8.decode(res.bodyBytes)));
  }

  Future<bool> get isLoggedIn async => (await _token) != null;

  // ── Avis (reviews) ──
  Future<List<Avis>> fetchAvis(String residenceId) async {
    final res = await http.get(Uri.parse('$baseUrl/residences/$residenceId/avis'));
    if (res.statusCode != 200) throw Exception('Erreur chargement avis');
    final data = jsonDecode(utf8.decode(res.bodyBytes)) as List;
    return data.map((e) => Avis.fromJson(e)).toList();
  }

  Future<List<DateTime>> fetchDatesReservees(String residenceId) async {
    final res = await http.get(Uri.parse('$baseUrl/residences/$residenceId/dates-reservees'));
    if (res.statusCode != 200) throw Exception('Erreur chargement disponibilités');
    // L'API renvoie des périodes {debut, fin} : on liste chaque nuit occupée.
    final data = jsonDecode(utf8.decode(res.bodyBytes)) as List;
    final jours = <DateTime>[];
    for (final p in data) {
      var jour = DateTime.parse(p['debut'] as String);
      final fin = DateTime.parse(p['fin'] as String);
      while (jour.isBefore(fin)) {
        jours.add(jour);
        jour = jour.add(const Duration(days: 1));
      }
    }
    return jours;
  }

  // ── Favoris ──
  Future<List<Residence>> fetchFavoris() async {
    final res = await http.get(Uri.parse('$baseUrl/favoris/'), headers: _headers(await _token));
    if (res.statusCode != 200) throw Exception('Erreur chargement favoris');
    final data = jsonDecode(utf8.decode(res.bodyBytes)) as List;
    return data.map((e) => Residence.fromJson(e)).toList();
  }

  Future<void> toggleFavori(String residenceId, bool add) async {
    final uri = Uri.parse('$baseUrl/favoris/$residenceId');
    final res = add
        ? await http.post(uri, headers: _headers(await _token))
        : await http.delete(uri, headers: _headers(await _token));
    if (res.statusCode >= 400) throw Exception('Erreur mise à jour favori');
  }

  // ── Réservations ──
  Future<Reservation> creerReservation({
    required String residenceId,
    required DateTime debut,
    required DateTime fin,
    int nbPersonnes = 1,
  }) async {
    final res = await http.post(
      Uri.parse('$baseUrl/reservations/'),
      headers: _headers(await _token),
      body: jsonEncode({
        'residence_id': int.parse(residenceId),
        'date_debut': jour(debut),
        'date_fin': jour(fin),
        'nb_personnes': nbPersonnes,
      }),
    );
    if (res.statusCode != 200 && res.statusCode != 201) {
      final data = jsonDecode(utf8.decode(res.bodyBytes));
      final detail = data['detail'];
      throw Exception(detail is String
          ? detail
          : (detail is List && detail.isNotEmpty ? detail.first['msg'] : 'Réservation refusée'));
    }
    return Reservation.fromJson(jsonDecode(utf8.decode(res.bodyBytes)));
  }

  Future<List<Reservation>> mesReservations() async {
    final res = await http.get(
      Uri.parse('$baseUrl/reservations/mes-reservations'),
      headers: _headers(await _token),
    );
    if (res.statusCode != 200) throw Exception('Erreur chargement réservations');
    final data = jsonDecode(utf8.decode(res.bodyBytes)) as List;
    return data.map((e) => Reservation.fromJson(e)).toList();
  }

  Future<List<Reservation>> reservationsProprietaire() async {
    final res = await http.get(
      Uri.parse('$baseUrl/reservations/proprietaire'),
      headers: _headers(await _token),
    );
    if (res.statusCode != 200) throw Exception('Erreur chargement réservations propriétaire');
    final data = jsonDecode(utf8.decode(res.bodyBytes)) as List;
    return data.map((e) => Reservation.fromJson(e)).toList();
  }

  Future<void> majStatutReservation(String id, String statut) async {
    final res = await http.put(
      Uri.parse('$baseUrl/reservations/$id/statut?statut=$statut'),
      headers: _headers(await _token),
    );
    if (res.statusCode >= 400) throw Exception('Erreur mise à jour statut');
  }

  // ── Paiement ──
  /// Opérateurs Mobile Money réellement ouverts côté serveur (liste vide = paiement fermé).
  Future<List<Map<String, dynamic>>> operateursDisponibles() async {
    final res = await http.get(Uri.parse('$baseUrl/paiements/operateurs'));
    if (res.statusCode != 200) return [];
    final data = jsonDecode(utf8.decode(res.bodyBytes));
    return ((data['operateurs'] as List?) ?? [])
        .cast<Map<String, dynamic>>()
        .where((o) => o['disponible'] == true)
        .toList();
  }

  Future<Map<String, dynamic>> initierPaiement(String reservationId, String operateur, String numero) async {
    final res = await http.post(
      Uri.parse('$baseUrl/paiements/initier'),
      headers: _headers(await _token),
      body:
          jsonEncode({'reservation_id': int.parse(reservationId), 'operateur': operateur, 'numero_telephone': numero}),
    );
    final data = jsonDecode(utf8.decode(res.bodyBytes));
    if (res.statusCode != 200) {
      throw Exception(data['detail'] is String ? data['detail'] : 'Erreur initiation paiement');
    }
    return data;
  }

  Future<String> statutPaiement(String paiementId) async {
    final res = await http.get(
      Uri.parse('$baseUrl/paiements/$paiementId/statut'),
      headers: _headers(await _token),
    );
    if (res.statusCode != 200) throw Exception('Erreur statut paiement');
    final data = jsonDecode(utf8.decode(res.bodyBytes));
    return data['statut'] as String;
  }

  // ── Messagerie ──
  Future<List<Conversation>> fetchConversations() async {
    final res = await http.get(
      Uri.parse('$baseUrl/messages/conversations'),
      headers: _headers(await _token),
    );
    if (res.statusCode != 200) throw Exception('Erreur chargement conversations');
    final data = jsonDecode(utf8.decode(res.bodyBytes)) as List;
    return data.map((e) => Conversation.fromJson(e)).toList();
  }

  Future<List<ChatMessage>> fetchMessages(String conversationId) async {
    final res = await http.get(
      Uri.parse('$baseUrl/messages/conversations/$conversationId/messages'),
      headers: _headers(await _token),
    );
    if (res.statusCode != 200) throw Exception('Erreur chargement messages');
    final data = jsonDecode(utf8.decode(res.bodyBytes)) as List;
    return data.map((e) => ChatMessage.fromJson(e)).toList();
  }

  /// URL du WebSocket temps réel (ws:// en dev http, wss:// si backend en https).
  /// Recherche géographique de suggestions (autocomplete d'adresse) — Photon/Komoot,
  /// limité à la Côte d'Ivoire, comme dans le site.
  Future<List<Map<String, dynamic>>> suggestionsAdresse(String q) async {
    if (q.trim().isEmpty) return [];
    final uri = Uri.parse(
      'https://photon.komoot.io/api/?q=${Uri.encodeComponent(q)}&limit=8&lang=fr&bbox=-8.6,4.3,-2.5,10.7',
    );
    final res = await http.get(uri).timeout(const Duration(seconds: 6));
    if (res.statusCode != 200) return [];
    final data = jsonDecode(utf8.decode(res.bodyBytes));
    final features = (data['features'] as List?) ?? [];
    return features
        .map((f) {
          final props = f['properties'] as Map<String, dynamic>;
          final coords = (f['geometry']['coordinates'] as List);
          return {
            'nom': props['name'] ?? props['street'] ?? '',
            'ville': props['city'] ?? '',
            'longitude': coords[0],
            'latitude': coords[1],
          };
        })
        .toList()
        .cast<Map<String, dynamic>>();
  }

  // ── Recherche de lieux (données REZI : quartiers, communes, villes, infrastructures ; sans accents ni casse) ──
  Future<List<LieuRecherche>> lieux(String q) async {
    if (q.trim().length < 2) return [];
    try {
      final d = await _json('GET', '/sig/recherche', query: {'q': q.trim(), 'limit': '12'});
      return (d as List).map((e) => LieuRecherche.fromJson(e as Map<String, dynamic>)).toList();
    } catch (_) {
      return [];
    }
  }

  /// Écoles, santé, marchés… autour d'un point (OpenStreetMap, importé par le serveur).
  Future<Map<String, dynamic>> autour(double lat, double lng, {int rayonM = 1500}) async =>
      (await _json('GET', '/sig/autour', query: {'lat': '$lat', 'lng': '$lng', 'rayon_m': '$rayonM'})) as Map<String, dynamic>;

  // ── Séjour : prix calculé par le serveur, annulation selon les conditions de l'hôte ──
  Future<Devis> devis(String residenceId, DateTime debut, DateTime fin, int nbPersonnes) async => Devis.fromJson(
      (await _json('GET', '/residences/$residenceId/devis',
          query: {'date_debut': jour(debut), 'date_fin': jour(fin), 'nb_personnes': '$nbPersonnes'})) as Map<String, dynamic>);

  Future<Map<String, dynamic>> apercuAnnulation(String reservationId) async =>
      (await _json('GET', '/reservations/$reservationId/annulation')) as Map<String, dynamic>;

  Future<Reservation> annulerReservation(String reservationId) async =>
      Reservation.fromJson((await _json('POST', '/reservations/$reservationId/annuler', corps: {})) as Map<String, dynamic>);

  // ── Vérification d'identité : pièce envoyée au serveur (privée), contrôlée par un administrateur ──
  Future<Map<String, dynamic>> mesPieces() async => (await _json('GET', '/users/me/pieces')) as Map<String, dynamic>;

  Future<Map<String, dynamic>> envoyerPiece(String type, Uint8List octets, String nomFichier) async {
    final req = http.MultipartRequest('POST', Uri.parse('$baseUrl/users/me/pieces'));
    final t = await _token;
    if (t != null) req.headers['Authorization'] = 'Bearer $t';
    req.fields['type'] = type;
    req.files.add(http.MultipartFile.fromBytes('fichier', octets, filename: nomFichier));
    final res = await http.Response.fromStream(await req.send());
    final texte = utf8.decode(res.bodyBytes);
    if (res.statusCode >= 400) {
      String message = 'Envoi impossible (${res.statusCode})';
      try {
        final d = jsonDecode(texte)['detail'];
        if (d is String) message = d;
      } catch (_) {}
      throw Exception(message);
    }
    return jsonDecode(texte) as Map<String, dynamic>;
  }

  // ── Supprimer soi-même ──
  Future<void> supprimerMonCompte(String motDePasse) => _json('POST', '/users/me/supprimer', corps: {'mot_de_passe': motDePasse});
  Future<void> supprimerConversation(String id) => _json('DELETE', '/messages/conversations/$id');
  Future<void> supprimerMessage(String id) => _json('DELETE', '/messages/$id');

  // ── Notifications push ──
  /// Enregistre le token FCM/APNs de l'appareil auprès du backend.
  /// Nécessite le package `firebase_messaging` configuré côté Flutter
  /// (google-services.json / GoogleService-Info.plist) — non inclus ici
  /// car cela dépend de votre projet Firebase.
  Future<void> enregistrerTokenNotification(String deviceToken) async {
    final res = await http.post(
      Uri.parse('$baseUrl/notifications/token'),
      headers: _headers(await _token),
      body: jsonEncode({'fcm_token': deviceToken}),
    );
    if (res.statusCode >= 400) throw Exception('Erreur enregistrement token notification');
  }

  // ── Espace professionnel (organisations, CRM) et dossiers de transaction ──
  /// Appel JSON générique : renvoie le corps décodé, ou lève une Exception avec le
  /// message du backend (« detail »), y compris les erreurs de validation 422.
  Future<dynamic> _json(String methode, String chemin, {Map<String, String>? query, Object? corps}) async {
    final uri = Uri.parse('$baseUrl$chemin').replace(queryParameters: query);
    final h = _headers(await _token);
    final body = corps == null ? null : jsonEncode(corps);
    final res = switch (methode) {
      'POST' => await http.post(uri, headers: h, body: body),
      'PUT' => await http.put(uri, headers: h, body: body),
      'DELETE' => await http.delete(uri, headers: h, body: body),
      _ => await http.get(uri, headers: h),
    };
    final texte = utf8.decode(res.bodyBytes);
    if (res.statusCode >= 400) {
      String message = 'Erreur (${res.statusCode})';
      try {
        final d = jsonDecode(texte)['detail'];
        if (d is String) message = d;
        if (d is List && d.isNotEmpty)
          message = (d.first['msg'] ?? message).toString().replaceFirst('Value error, ', '');
      } catch (_) {}
      throw Exception(message);
    }
    return texte.isEmpty ? null : jsonDecode(texte);
  }

  Future<List<Organisation>> mesOrganisations() async =>
      ((await _json('GET', '/organisations/')) as List).map((e) => Organisation.fromJson(e)).toList();

  Future<List<ClientCrm>> clientsCrm(int orgId) async =>
      ((await _json('GET', '/crm/$orgId/clients')) as List).map((e) => ClientCrm.fromJson(e)).toList();

  Future<List<Prospect>> prospects(int orgId, {String? statut}) async =>
      ((await _json('GET', '/crm/$orgId/leads', query: {if (statut != null) 'statut': statut}) as List))
          .map((e) => Prospect.fromJson(e))
          .toList();

  /// Prospect saisi sur le terrain : crée la fiche client puis le prospect.
  Future<Prospect> nouveauProspect(int orgId,
      {required String nom,
      String? prenom,
      String? telephone,
      String? email,
      String? source,
      String? message,
      bool consentement = false}) async {
    final client = await _json('POST', '/crm/$orgId/clients', corps: {
      'types': ['prospect'],
      'nom': nom,
      'prenom': prenom,
      'telephone': telephone,
      'email': email,
      'source': source,
      'consentement_contact': consentement,
    });
    return Prospect.fromJson(await _json('POST', '/crm/$orgId/leads',
        corps: {'client_id': client['id'], 'source': source, 'message': message}));
  }

  Future<void> statutProspect(int orgId, int leadId, String statut, {String? motifPerte}) =>
      _json('POST', '/crm/$orgId/leads/$leadId/statut', corps: {'statut': statut, 'motif_perte': motifPerte});

  /// Note d'échange (appel, WhatsApp…) ; un prospect « nouveau » passe à « contacté ».
  Future<void> noterEchange(int orgId, {required int clientId, required String type, String? contenu, int? leadId}) =>
      _json('POST', '/crm/$orgId/interactions',
          corps: {'client_id': clientId, 'type': type, 'contenu': contenu, 'lead_id': leadId});

  Future<List<RendezVous>> agenda(int orgId, {DateTime? debut, DateTime? fin}) async =>
      ((await _json('GET', '/crm/$orgId/rendez-vous', query: {
        if (debut != null) 'debut': debut.toUtc().toIso8601String(),
        if (fin != null) 'fin': fin.toUtc().toIso8601String(),
      })) as List)
          .map((e) => RendezVous.fromJson(e))
          .toList();

  Future<void> compteRendu(int orgId, int rdvId, {required String statut, String? texte, String? interet}) =>
      _json('POST', '/crm/$orgId/rendez-vous/$rdvId/compte-rendu',
          corps: {'statut': statut, 'compte_rendu': texte, 'interet_client': interet});

  Future<List<BienPro>> biensGeres(int orgId) async => ((await _json(
        'GET',
        '/biens/',
        query: {'mes_biens': 'true', 'organisation_id': '$orgId', 'limit': '200'},
      )) as List)
          .map((e) => BienPro.fromJson(e as Map<String, dynamic>, urlAbsolue))
          .toList();

  Future<BienPro> bienPro(int id) async =>
      BienPro.fromJson((await _json('GET', '/biens/$id')) as Map<String, dynamic>, urlAbsolue);

  /// Photo prise sur le terrain, envoyée telle quelle (octets : fonctionne aussi sur Flutter web).
  Future<void> ajouterPhotoBien(int bienId, Uint8List octets, String nomFichier, {String? piece}) async {
    final req = http.MultipartRequest('POST', Uri.parse('$baseUrl/biens/$bienId/medias'))
      ..headers.addAll({if (await _token != null) 'Authorization': 'Bearer ${await _token}'})
      ..fields['type'] = 'photo';
    if (piece != null) req.fields['piece'] = piece;
    req.files.add(http.MultipartFile.fromBytes('fichier', octets, filename: nomFichier));
    final res = await http.Response.fromStream(await req.send());
    if (res.statusCode >= 400) {
      String message = 'Envoi impossible (${res.statusCode})';
      try {
        final d = jsonDecode(utf8.decode(res.bodyBytes))['detail'];
        if (d is String) message = d;
      } catch (_) {}
      throw Exception(message);
    }
  }

  Future<List<Bail>> mesBaux() async =>
      ((await _json('GET', '/location/baux')) as List).map((e) => Bail.fromJson(e as Map<String, dynamic>)).toList();

  Future<Bail> bail(int id) async => Bail.fromJson((await _json('GET', '/location/baux/$id')) as Map<String, dynamic>);

  Future<List<DossierResume>> mesDossiers() async =>
      ((await _json('GET', '/transactions/')) as List).map((e) => DossierResume.fromJson(e)).toList();

  Future<Dossier> dossier(int id) async => Dossier.fromJson(await _json('GET', '/transactions/$id'));

  Future<Dossier> validerEtape(int id, String code, {String? commentaire}) async => Dossier.fromJson(
      await _json('POST', '/transactions/$id/etapes/$code/valider', corps: {'commentaire': commentaire}));

  Future<List<MessageDossier>> messagesDossier(int id) async =>
      ((await _json('GET', '/transactions/$id/messages')) as List).map((e) => MessageDossier.fromJson(e)).toList();

  Future<void> ecrireDossier(int id, String contenu) =>
      _json('POST', '/transactions/$id/messages', corps: {'contenu': contenu});

  Uri messagesWebSocketUrl(String userId, String token) {
    // API sur la même origine (« /api », Flutter web) : hôte et protocole de la page (https → wss)
    final base = baseUrl.startsWith('http') ? baseUrl : '${Uri.base.origin}$baseUrl';
    final isSecure = base.startsWith('https');
    final host = base.replaceFirst(RegExp(r'^https?://'), '').replaceFirst(RegExp(r'/api/?$'), '');
    return Uri.parse('${isSecure ? 'wss' : 'ws'}://$host/api/messages/ws/$userId?token=$token');
  }
}
