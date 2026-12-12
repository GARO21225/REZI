import 'dart:async';

import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../models/residence.dart';
import '../services/api_service.dart';
import '../theme/rezi_theme.dart';
import '../widgets/residence_card.dart';
import 'residence_detail_screen.dart';

/// Accueil façon plateformes de réservation (même logique que le site) :
/// recherche unique « Où allez-vous ? » (lieu · dates · voyageurs), catégories tirées des vraies
/// annonces, grandes cartes photo. Avec des dates, le SERVEUR ne renvoie que les logements libres.
/// (Avant : bannière « Offres limitées ce mois-ci » inventée, localisation « Grand Abidjan » fixe,
/// cœurs qui n'enregistraient rien.)
class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  final _api = ApiService();
  late Future<List<Residence>> _future;
  final _destCtrl = TextEditingController();
  Set<String> _favoris = {};
  List<LieuRecherche> _suggestions = [];
  LieuRecherche? _lieu;
  DateTimeRange? _dates;
  int _voyageurs = 0;
  String _categorie = '';   // '' = tout ; '@instant' = réservation instantanée
  String _tri = 'pertinence';
  Timer? _attente;
  final _df = DateFormat('d MMM', 'fr_FR');

  @override
  void initState() {
    super.initState();
    _future = _charger();
    _chargerFavoris();
  }

  @override
  void dispose() {
    _attente?.cancel();
    _destCtrl.dispose();
    super.dispose();
  }

  Future<List<Residence>> _charger() => _api.fetchResidences(
        lat: _lieu?.lat,
        lng: _lieu?.lng,
        rayonKm: _lieu?.rayonKm,
        dateDebut: _dates?.start,
        dateFin: _dates?.end,
        voyageurs: _voyageurs > 0 ? _voyageurs : null,
        tri: _tri == 'pertinence' ? null : _tri,
      );

  void _reload() => setState(() => _future = _charger());

  Future<void> _chargerFavoris() async {
    if (!await _api.isLoggedIn) return;
    try {
      final f = await _api.fetchFavoris();
      if (mounted) setState(() => _favoris = f.map((r) => r.id).toSet());
    } catch (_) {}
  }

  Future<void> _basculerFavori(Residence r, bool ajouter) async {
    if (!await _api.isLoggedIn) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Connectez-vous pour enregistrer vos favoris')));
      }
      return;
    }
    setState(() => ajouter ? _favoris.add(r.id) : _favoris.remove(r.id));
    try {
      await _api.toggleFavori(r.id, ajouter);
    } catch (_) {
      if (mounted) setState(() => ajouter ? _favoris.remove(r.id) : _favoris.add(r.id));
    }
  }

  void _surSaisie(String q) {
    _attente?.cancel();
    if (_lieu != null) setState(() => _lieu = null);
    if (q.trim().length < 2) {
      setState(() => _suggestions = []);
      return;
    }
    _attente = Timer(const Duration(milliseconds: 300), () async {
      final l = await _api.lieux(q);
      if (mounted && _destCtrl.text == q) setState(() => _suggestions = l);
    });
  }

  void _choisirLieu(LieuRecherche l) {
    FocusScope.of(context).unfocus();
    _destCtrl.text = l.nom;
    setState(() { _lieu = l; _suggestions = []; });
    _reload();
  }

  void _effacerLieu() {
    _destCtrl.clear();
    setState(() { _lieu = null; _suggestions = []; });
    _reload();
  }

  Future<void> _choisirDates() async {
    final now = DateTime.now();
    final r = await showDateRangePicker(
      context: context,
      firstDate: DateTime(now.year, now.month, now.day),
      lastDate: now.add(const Duration(days: 365)),
      initialDateRange: _dates,
      helpText: 'Arrivée → départ',
      saveText: 'Valider',
    );
    if (r == null) return;
    setState(() => _dates = r);
    _reload();
  }

  Future<void> _choisirVoyageurs() async {
    var n = _voyageurs == 0 ? 1 : _voyageurs;
    final ok = await showModalBottomSheet<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, maj) => Padding(
          padding: const EdgeInsets.fromLTRB(24, 20, 24, 28),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Text('Voyageurs', style: Theme.of(ctx).textTheme.titleMedium),
            const SizedBox(height: 16),
            Row(mainAxisAlignment: MainAxisAlignment.center, children: [
              IconButton.outlined(tooltip: 'Moins', onPressed: n > 1 ? () => maj(() => n--) : null, icon: const Icon(Icons.remove)),
              SizedBox(width: 64, child: Text('$n', textAlign: TextAlign.center, style: Theme.of(ctx).textTheme.titleLarge)),
              IconButton.outlined(tooltip: 'Plus', onPressed: n < 50 ? () => maj(() => n++) : null, icon: const Icon(Icons.add)),
            ]),
            const SizedBox(height: 16),
            SizedBox(width: double.infinity, child: ReziPrimaryButton(label: 'Valider', onPressed: () => Navigator.pop(ctx, true))),
          ]),
        ),
      ),
    );
    if (ok == true) {
      setState(() => _voyageurs = n);
      _reload();
    }
  }

  int get _nuits => _dates == null ? 0 : _dates!.end.difference(_dates!.start).inDays;

  Widget _champ(IconData icone, String libelle, String valeur, VoidCallback onTap, {bool actif = false}) => Expanded(
        child: InkWell(
          borderRadius: BorderRadius.circular(ReziTokens.radiusMd),
          onTap: onTap,
          child: Container(
            constraints: const BoxConstraints(minHeight: 56),
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            decoration: BoxDecoration(
              border: Border.all(color: ReziTokens.border),
              borderRadius: BorderRadius.circular(ReziTokens.radiusMd),
            ),
            child: Row(children: [
              Icon(icone, size: 18, color: ReziTokens.textMuted),
              const SizedBox(width: 8),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
                  Text(libelle, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700)),
                  Text(valeur, maxLines: 1, overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: 14, color: actif ? ReziTokens.text : ReziTokens.textMuted)),
                ]),
              ),
            ]),
          ),
        ),
      );

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context).textTheme;
    return Scaffold(
      backgroundColor: ReziTokens.bg,
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: () async => _reload(),
          child: CustomScrollView(
            slivers: [
              // ── Recherche unique ──
              SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
                  child: Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: ReziTokens.surface,
                      borderRadius: BorderRadius.circular(ReziTokens.radiusLg),
                      boxShadow: [BoxShadow(color: Colors.black.withValues(alpha: 0.07), blurRadius: 18, offset: const Offset(0, 6))],
                    ),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                      Text('Où allez-vous ?', style: t.titleLarge),
                      const SizedBox(height: 10),
                      TextField(
                        controller: _destCtrl,
                        textInputAction: TextInputAction.search,
                        style: const TextStyle(fontSize: 16),
                        decoration: InputDecoration(
                          hintText: 'Quartier, ville, école, hôpital…',
                          prefixIcon: const Icon(Icons.search_rounded, size: 20),
                          suffixIcon: _destCtrl.text.isNotEmpty
                              ? IconButton(tooltip: 'Effacer', icon: const Icon(Icons.close_rounded, size: 18), onPressed: _effacerLieu)
                              : null,
                        ),
                        onChanged: _surSaisie,
                      ),
                      if (_suggestions.isNotEmpty)
                        Container(
                          margin: const EdgeInsets.only(top: 6),
                          decoration: BoxDecoration(
                            border: Border.all(color: ReziTokens.border),
                            borderRadius: BorderRadius.circular(ReziTokens.radiusMd),
                          ),
                          child: Column(
                            children: _suggestions.take(8).map((s) => ListTile(
                                  dense: true,
                                  leading: Icon(s.type == 'poi' ? Icons.place_outlined : Icons.location_city_rounded,
                                      size: 20, color: ReziTokens.primary),
                                  title: Text(s.nom, style: const TextStyle(fontWeight: FontWeight.w600)),
                                  subtitle: Text(s.type == 'poi'
                                      ? 'Infrastructure${s.categorie != null ? ' · ${s.categorie}' : ''}'
                                      : '${s.type[0].toUpperCase()}${s.type.substring(1)}${s.nbLogements > 0 ? ' · ${s.nbLogements} logement(s)' : ''}'),
                                  onTap: () => _choisirLieu(s),
                                )).toList(),
                          ),
                        ),
                      const SizedBox(height: 8),
                      Row(children: [
                        _champ(Icons.calendar_today_rounded, 'Dates',
                            _dates == null ? 'Ajouter' : '${_df.format(_dates!.start)} → ${_df.format(_dates!.end)}', _choisirDates,
                            actif: _dates != null),
                        const SizedBox(width: 8),
                        _champ(Icons.group_outlined, 'Voyageurs', _voyageurs == 0 ? 'Ajouter' : '$_voyageurs', _choisirVoyageurs,
                            actif: _voyageurs > 0),
                      ]),
                    ]),
                  ),
                ),
              ),
              // ── Catégories (réelles) + tri ──
              FutureBuilder<List<Residence>>(
                future: _future,
                builder: (context, snap) {
                  final items = snap.data ?? [];
                  final types = <String, int>{};
                  for (final r in items) {
                    types[r.type] = (types[r.type] ?? 0) + 1;
                  }
                  final cats = <MapEntry<String, String>>[
                    const MapEntry('', 'Tout'),
                    ...types.keys.map((k) => MapEntry(k, ResidenceCard.libelleType(k))),
                    if (items.any((r) => r.reservationInstantanee)) const MapEntry('@instant', 'Instantanée'),
                  ];
                  return SliverToBoxAdapter(
                    child: Padding(
                      padding: const EdgeInsets.fromLTRB(16, 14, 16, 0),
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        SizedBox(
                          height: 40,
                          child: ListView(
                            scrollDirection: Axis.horizontal,
                            children: cats.map((c) => Padding(
                                  padding: const EdgeInsets.only(right: 8),
                                  child: ChoiceChip(
                                    avatar: c.key == '@instant' ? const Icon(Icons.bolt_rounded, size: 16) : null,
                                    label: Text(c.value),
                                    selected: _categorie == c.key,
                                    onSelected: (_) => setState(() => _categorie = c.key),
                                  ),
                                )).toList(),
                          ),
                        ),
                        const SizedBox(height: 6),
                        Row(children: [
                          Expanded(
                            child: Text(
                              '${items.length} logement(s)${_lieu != null ? ' près de ${_lieu!.nom}' : ''}',
                              style: t.bodyMedium,
                              maxLines: 1, overflow: TextOverflow.ellipsis,
                            ),
                          ),
                          DropdownButton<String>(
                            value: _tri,
                            underline: const SizedBox.shrink(),
                            items: const [
                              DropdownMenuItem(value: 'pertinence', child: Text('Pertinence')),
                              DropdownMenuItem(value: 'prix_asc', child: Text('Prix croissant')),
                              DropdownMenuItem(value: 'prix_desc', child: Text('Prix décroissant')),
                              DropdownMenuItem(value: 'note', child: Text('Mieux notés')),
                            ],
                            onChanged: (v) {
                              setState(() => _tri = v ?? 'pertinence');
                              _reload();
                            },
                          ),
                        ]),
                      ]),
                    ),
                  );
                },
              ),
              // ── Liste ──
              FutureBuilder<List<Residence>>(
                future: _future,
                builder: (context, snap) {
                  if (snap.connectionState == ConnectionState.waiting) {
                    return const SliverToBoxAdapter(
                      child: Padding(padding: EdgeInsets.all(48), child: Center(child: CircularProgressIndicator())),
                    );
                  }
                  if (snap.hasError) {
                    return SliverToBoxAdapter(
                      child: Padding(
                        padding: const EdgeInsets.all(24),
                        child: Column(children: [
                          Text('Impossible de charger les logements.', textAlign: TextAlign.center, style: t.bodyMedium),
                          TextButton(onPressed: _reload, child: const Text('Réessayer')),
                        ]),
                      ),
                    );
                  }
                  var items = snap.data ?? [];
                  if (_categorie == '@instant') {
                    items = items.where((r) => r.reservationInstantanee).toList();
                  } else if (_categorie.isNotEmpty) {
                    items = items.where((r) => r.type == _categorie).toList();
                  }
                  if (items.isEmpty) {
                    return SliverToBoxAdapter(
                      child: Padding(
                        padding: const EdgeInsets.all(40),
                        child: Column(children: [
                          const Icon(Icons.search_off_rounded, size: 40, color: ReziTokens.textMuted),
                          const SizedBox(height: 10),
                          Text('Aucun logement ne correspond', style: t.titleMedium),
                          const SizedBox(height: 4),
                          Text("Essayez d'autres dates, un lieu plus large ou moins de filtres.",
                              textAlign: TextAlign.center, style: t.bodyMedium),
                        ]),
                      ),
                    );
                  }
                  return SliverPadding(
                    padding: const EdgeInsets.fromLTRB(16, 8, 16, 110),
                    sliver: SliverList.separated(
                      itemCount: items.length,
                      separatorBuilder: (_, __) => const SizedBox(height: 24),
                      itemBuilder: (context, i) {
                        final r = items[i];
                        return ResidenceCard(
                          residence: r,
                          photoAspectRatio: 20 / 17,
                          nuits: _nuits,
                          isFavori: _favoris.contains(r.id),
                          onToggleFavori: (v) => _basculerFavori(r, v),
                          onTap: () => Navigator.of(context).push(
                            reziPageRoute(ResidenceDetailScreen(id: r.id, dates: _dates, voyageurs: _voyageurs > 0 ? _voyageurs : 1)),
                          ),
                        );
                      },
                    ),
                  );
                },
              ),
            ],
          ),
        ),
      ),
    );
  }
}
