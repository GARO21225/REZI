import 'package:flutter/material.dart';
import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import '../models/residence.dart';
import '../models/extra_models.dart';
import '../services/api_service.dart';
import '../theme/rezi_theme.dart';
import '../widgets/residence_card.dart' show ResidenceCard;
import 'package:intl/intl.dart';

class ResidenceDetailScreen extends StatefulWidget {
  final String id;
  /// Dates et voyageurs déjà choisis dans la recherche (repris dans la réservation).
  final DateTimeRange? dates;
  final int voyageurs;
  const ResidenceDetailScreen({super.key, required this.id, this.dates, this.voyageurs = 1});

  @override
  State<ResidenceDetailScreen> createState() => _ResidenceDetailScreenState();
}

class _ResidenceDetailScreenState extends State<ResidenceDetailScreen> {
  final _api = ApiService();
  late Future<Residence> _future;
  bool _favori = false;
  int _photoIndex = 0;
  final _pageCtrl = PageController();
  bool _descriptionOuverte = false;

  @override
  void initState() {
    super.initState();
    _future = _api.fetchResidence(widget.id);
    _autour = _chargerAutour();
    _api.isLoggedIn.then((ok) async {
      if (!ok) return;
      try {
        final f = await _api.fetchFavoris();
        if (mounted) setState(() => _favori = f.any((x) => x.id == widget.id));
      } catch (_) {}
    });
  }

  late Future<Map<String, dynamic>> _autour;

  Future<Map<String, dynamic>> _chargerAutour() async {
    try {
      final r = await _future;
      if (r.latitude == 0 && r.longitude == 0) return {};
      return await _api.autour(r.latitude, r.longitude);
    } catch (_) {
      return {};
    }
  }

  Future<void> _basculerFavori() async {
    if (!await _api.isLoggedIn) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Connectez-vous pour enregistrer vos favoris')));
      }
      return;
    }
    final v = !_favori;
    setState(() => _favori = v);
    try {
      await _api.toggleFavori(widget.id, v);
    } catch (_) {
      if (mounted) setState(() => _favori = !v);
    }
  }

  /// Réservation : dates + voyageurs, puis le DÉTAIL DU PRIX CALCULÉ PAR LE SERVEUR (nuits, réduction,
  /// ménage, séjour minimum, disponibilité) avant de confirmer. Avant : dates seules, prix jamais montré.
  Future<void> _reserver(BuildContext context, Residence r) async {
    if (!await _api.isLoggedIn) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Connectez-vous pour réserver')));
      }
      return;
    }
    if (!context.mounted) return;
    final now = DateTime.now();
    DateTimeRange? dates = widget.dates;
    dates ??= await showDateRangePicker(
      context: context,
      firstDate: DateTime(now.year, now.month, now.day),
      lastDate: now.add(const Duration(days: 365)),
      helpText: 'Arrivée → départ',
    );
    if (dates == null || !context.mounted) return;
    var voyageurs = widget.voyageurs.clamp(1, r.capacite < 1 ? 1 : r.capacite);
    Future<Devis> chiffrer() => _api.devis(r.id, dates!.start, dates.end, voyageurs);
    var devis = chiffrer();
    final confirme = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, maj) => Padding(
          padding: const EdgeInsets.fromLTRB(20, 20, 20, 28),
          child: FutureBuilder<Devis>(
            future: devis,
            builder: (ctx, snap) {
              final d = snap.data;
              final t = Theme.of(ctx).textTheme;
              String f(double v) => ResidenceCard.prix(v, r.devise);
              Widget ligne(String a, String b, {Color? c, bool gras = false}) => Padding(
                    padding: const EdgeInsets.symmetric(vertical: 3),
                    child: Row(children: [
                      Expanded(child: Text(a, style: TextStyle(color: c, fontWeight: gras ? FontWeight.w700 : null))),
                      Text(b, style: TextStyle(color: c, fontWeight: gras ? FontWeight.w700 : null)),
                    ]),
                  );
              return Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                Text(r.titre, style: t.titleMedium, maxLines: 1, overflow: TextOverflow.ellipsis),
                const SizedBox(height: 4),
                Text('${DateFormat('d MMM', 'fr_FR').format(dates!.start)} → ${DateFormat('d MMM yyyy', 'fr_FR').format(dates.end)}',
                    style: t.bodyMedium),
                const SizedBox(height: 10),
                Row(children: [
                  const Expanded(child: Text('Voyageurs', style: TextStyle(fontWeight: FontWeight.w600))),
                  IconButton(tooltip: 'Moins', onPressed: voyageurs > 1 ? () => maj(() { voyageurs--; devis = chiffrer(); }) : null,
                      icon: const Icon(Icons.remove_circle_outline)),
                  Text('$voyageurs', style: t.titleMedium),
                  IconButton(tooltip: 'Plus', onPressed: voyageurs < r.capacite ? () => maj(() { voyageurs++; devis = chiffrer(); }) : null,
                      icon: const Icon(Icons.add_circle_outline)),
                ]),
                const Divider(),
                if (snap.connectionState == ConnectionState.waiting)
                  const Padding(padding: EdgeInsets.all(16), child: Center(child: CircularProgressIndicator()))
                else if (snap.hasError)
                  Text(snap.error.toString().replaceFirst('Exception: ', ''), style: const TextStyle(color: ReziTokens.danger))
                else if (d != null) ...[
                  ligne('${f(d.prixParNuit)} × ${d.nuits} nuit${d.nuits > 1 ? 's' : ''}', f(d.sousTotal)),
                  if (d.reduction > 0) ligne('${d.reductionLibelle ?? 'Réduction'} (−${d.reductionPct} %)', '− ${f(d.reduction)}', c: ReziTokens.success),
                  if (d.fraisMenage > 0) ligne('Frais de ménage', f(d.fraisMenage)),
                  const Divider(),
                  ligne('Total', f(d.total), gras: true),
                  const SizedBox(height: 4),
                  Text(d.instantanee ? 'Confirmée immédiatement · aucun frais caché' : "Envoyée à l'hôte, qui confirme · aucun frais caché",
                      style: t.bodySmall),
                  if (!d.disponible)
                    const Padding(padding: EdgeInsets.only(top: 6),
                        child: Text('Ces dates ne sont plus disponibles.', style: TextStyle(color: ReziTokens.danger))),
                ],
                const SizedBox(height: 16),
                ReziPrimaryButton(
                  label: d == null ? 'Réserver' : (d.instantanee ? 'Réserver — ${f(d.total)}' : 'Demander — ${f(d.total)}'),
                  fullWidth: true,
                  onPressed: (d != null && d.disponible) ? () => Navigator.pop(ctx, true) : null,
                ),
              ]);
            },
          ),
        ),
      ),
    );
    if (confirme != true || !context.mounted) return;
    try {
      final reservation = await _api.creerReservation(
        residenceId: r.id, debut: dates.start, fin: dates.end, nbPersonnes: voyageurs,
      );
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text(reservation.statut == 'confirmee' ? 'Réservation confirmée' : "Demande envoyée à l'hôte"),
      ));
      await _proposerPaiement(context, reservation);
    } catch (e) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(e.toString().replaceFirst('Exception: ', ''))),
      );
    }
  }

  /// Après la réservation : paiement Mobile Money si le serveur en propose un,
  /// sinon message clair (jamais de faux paiement).
  Future<void> _proposerPaiement(BuildContext context, Reservation reservation) async {
    final operateurs = await _api.operateursDisponibles();
    if (!context.mounted) return;
    if (operateurs.isEmpty) {
      await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Réservation enregistrée'),
          content: const Text(
            "Le paiement en ligne n'est pas encore ouvert sur REZI. "
            'Le propriétaire va confirmer votre demande et vous contacter pour le règlement.',
          ),
          actions: [TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Compris'))],
        ),
      );
      return;
    }
    String operateur = operateurs.first['id'] as String;
    final numero = TextEditingController();
    String? erreur;
    bool envoi = false;
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheet) => Padding(
          padding: EdgeInsets.fromLTRB(20, 20, 20, MediaQuery.of(ctx).viewInsets.bottom + 20),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('Payer ${reservation.montant.toStringAsFixed(0)} FCFA (+ frais opérateur)',
                  style: Theme.of(ctx).textTheme.titleMedium),
              const SizedBox(height: 12),
              Wrap(
                spacing: 8,
                children: [
                  for (final o in operateurs)
                    ChoiceChip(
                      label: Text(o['nom'] as String),
                      selected: operateur == o['id'],
                      onSelected: (_) => setSheet(() => operateur = o['id'] as String),
                    ),
                ],
              ),
              const SizedBox(height: 12),
              TextField(
                controller: numero,
                keyboardType: TextInputType.phone,
                decoration: const InputDecoration(hintText: 'Numéro Mobile Money (ex. 0700000000)'),
              ),
              if (erreur != null) ...[
                const SizedBox(height: 8),
                Text(erreur!, style: const TextStyle(color: ReziTokens.danger, fontSize: 12)),
              ],
              const SizedBox(height: 16),
              SizedBox(
                width: double.infinity,
                child: envoi
                    ? const Center(child: CircularProgressIndicator())
                    : ReziPrimaryButton(
                        label: 'Payer',
                        onPressed: () async {
                          setSheet(() { envoi = true; erreur = null; });
                          try {
                            final p = await _api.initierPaiement(reservation.id, operateur, numero.text.trim());
                            if (!ctx.mounted) return;
                            Navigator.pop(ctx);
                            final lien = p['payment_url'] ?? p['wave_launch_url'];
                            await showDialog<void>(
                              context: context,
                              builder: (d) => AlertDialog(
                                title: Text(p['simule'] == true ? 'Paiement de TEST (simulation)' : 'Validez le paiement'),
                                content: SelectableText([
                                  p['instruction'] ?? '',
                                  if (lien != null) '\nLien de paiement : $lien',
                                  'Référence : ${p['reference'] ?? ''}',
                                ].join('\n')),
                                actions: [TextButton(onPressed: () => Navigator.pop(d), child: const Text('OK'))],
                              ),
                            );
                          } catch (e) {
                            setSheet(() { envoi = false; erreur = e.toString().replaceFirst('Exception: ', ''); });
                          }
                        },
                      ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      extendBodyBehindAppBar: true,
      body: FutureBuilder<Residence>(
        future: _future,
        builder: (context, snap) {
          if (snap.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError || !snap.hasData) {
            return Center(child: Text('Erreur : ${snap.error}'));
          }
          final r = snap.data!;
          return TweenAnimationBuilder<double>(
            tween: Tween(begin: 0, end: 1),
            duration: const Duration(milliseconds: 350),
            curve: Curves.easeOut,
            builder: (context, value, child) => Opacity(opacity: value, child: child),
            child: Stack(
            children: [
              CustomScrollView(
                slivers: [
                  // ── Carrousel photo plein écran, avec effet parallax/stretch au scroll ──
                  SliverAppBar(
                    expandedHeight: 340,
                    pinned: false,
                    stretch: true,
                    backgroundColor: Colors.transparent,
                    automaticallyImplyLeading: false,
                    stretchTriggerOffset: 100,
                    onStretchTrigger: () async {},
                    flexibleSpace: FlexibleSpaceBar(
                      stretchModes: const [StretchMode.zoomBackground],
                      background: Stack(
                      children: [
                        Positioned.fill(
                          child: r.photos.isEmpty
                              ? Container(color: Theme.of(context).colorScheme.surfaceContainerHighest)
                              : PageView.builder(
                                  controller: _pageCtrl,
                                  itemCount: r.photos.length,
                                  onPageChanged: (i) => setState(() => _photoIndex = i),
                                  itemBuilder: (_, i) => i == 0
                                      ? Hero(
                                          tag: 'residence-photo-${r.id}',
                                          child: CachedNetworkImage(
                                            imageUrl: r.photos[i], fit: BoxFit.cover, width: double.infinity,
                                          ),
                                        )
                                      : CachedNetworkImage(
                                          imageUrl: r.photos[i], fit: BoxFit.cover, width: double.infinity,
                                        ),
                                ),
                        ),
                        if (r.photos.length > 1)
                          Positioned(
                            bottom: 14, left: 0, right: 0,
                            child: Row(
                              mainAxisAlignment: MainAxisAlignment.center,
                              children: List.generate(r.photos.length, (i) => AnimatedContainer(
                                duration: const Duration(milliseconds: 200),
                                margin: const EdgeInsets.symmetric(horizontal: 3),
                                width: i == _photoIndex ? 18 : 6,
                                height: 6,
                                decoration: BoxDecoration(
                                  color: i == _photoIndex ? Colors.white : Colors.white38,
                                  borderRadius: BorderRadius.circular(3),
                                ),
                              )),
                            ),
                          ),
                        // ── Pastille note + type, façon "4.9 Apartment" de la référence ──
                        Positioned(
                          bottom: 26, left: 16,
                          child: Row(
                            children: [
                              if (r.note != null && r.nbAvis > 0)
                                Container(
                                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                                  decoration: BoxDecoration(
                                    color: Colors.white,
                                    borderRadius: BorderRadius.circular(ReziTokens.radiusPill),
                                  ),
                                  child: Row(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      const Icon(Icons.star_rounded, size: 14, color: ReziTokens.accent),
                                      const SizedBox(width: 3),
                                      Text(r.note!.toStringAsFixed(1),
                                          style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: ReziTokens.text)),
                                    ],
                                  ),
                                ),
                              const SizedBox(width: 8),
                              Container(
                                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                                decoration: BoxDecoration(
                                  color: ReziTokens.disponibleBadgeColor(r.disponible),
                                  borderRadius: BorderRadius.circular(ReziTokens.radiusPill),
                                ),
                                child: Text(
                                  r.disponible ? r.type : 'Indisponible',
                                  style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: Colors.white),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                    ),
                  ),
                  // ── Contenu ──
                  SliverToBoxAdapter(
                    child: Container(
                      decoration: BoxDecoration(
                        color: Theme.of(context).scaffoldBackgroundColor,
                        borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
                      ),
                      transform: Matrix4.translationValues(0, -20, 0),
                      padding: const EdgeInsets.fromLTRB(20, 20, 20, 110),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(r.titre, style: Theme.of(context).textTheme.displayMedium),
                                    const SizedBox(height: 4),
                                    Row(
                                      children: [
                                        const Icon(Icons.location_on_outlined, size: 14, color: ReziTokens.textMuted),
                                        const SizedBox(width: 4),
                                        Expanded(child: Text(r.adresse ?? r.type,
                                            style: Theme.of(context).textTheme.bodyMedium)),
                                      ],
                                    ),
                                  ],
                                ),
                              ),
                              if (r.note != null && r.nbAvis > 0)
                                Container(
                                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                                  decoration: BoxDecoration(
                                    color: Theme.of(context).colorScheme.surfaceContainerHighest,
                                    borderRadius: BorderRadius.circular(ReziTokens.radiusMd),
                                  ),
                                  child: Row(
                                    children: [
                                      const Icon(Icons.star_rounded, size: 16, color: ReziTokens.accent),
                                      const SizedBox(width: 4),
                                      Text(r.note!.toStringAsFixed(1),
                                          style: Theme.of(context).textTheme.titleMedium),
                                    ],
                                  ),
                                ),
                            ],
                          ),
                          const SizedBox(height: 20),
                          // ── Équipements clés (icônes rapides, façon référence 3) ──
                          Row(
                            children: [
                              _InfoPill(icon: Icons.home_work_outlined, label: ResidenceCard.libelleType(r.type)),
                              const SizedBox(width: 10),
                              _InfoPill(
                                icon: r.disponible ? Icons.check_circle_outline : Icons.cancel_outlined,
                                label: r.disponible ? 'Disponible' : 'Indisponible',
                                color: r.disponible ? ReziTokens.success : ReziTokens.danger,
                              ),
                            ],
                          ),
                          if (r.description != null) ...[
                            const SizedBox(height: 24),
                            Text('Description', style: Theme.of(context).textTheme.titleMedium),
                            const SizedBox(height: 8),
                            Text(
                              r.description!,
                              maxLines: _descriptionOuverte ? null : 3,
                              overflow: _descriptionOuverte ? null : TextOverflow.ellipsis,
                              style: Theme.of(context).textTheme.bodyLarge?.copyWith(height: 1.5),
                            ),
                            GestureDetector(
                              onTap: () => setState(() => _descriptionOuverte = !_descriptionOuverte),
                              child: Padding(
                                padding: const EdgeInsets.only(top: 4),
                                child: Text(_descriptionOuverte ? 'Voir moins' : 'Voir plus',
                                    style: const TextStyle(color: ReziTokens.accent, fontSize: 12, fontWeight: FontWeight.w700)),
                              ),
                            ),
                          ],
                          const SizedBox(height: 24),
                          // ── Bon à savoir (réglé par l'hôte) ──
                          Text('Bon à savoir', style: Theme.of(context).textTheme.titleMedium),
                          const SizedBox(height: 8),
                          Wrap(spacing: 8, runSpacing: 8, children: [
                            _InfoPill(
                              icon: r.reservationInstantanee ? Icons.bolt_rounded : Icons.mark_email_unread_outlined,
                              label: r.reservationInstantanee ? 'Réservation instantanée' : "Sur demande : l'hôte confirme",
                            ),
                            _InfoPill(icon: Icons.schedule_rounded, label: 'Arrivée dès ${r.heureArrivee} · départ avant ${r.heureDepart}'),
                            _InfoPill(icon: Icons.group_outlined, label: '${r.capacite} voyageur${r.capacite > 1 ? 's' : ''} · ${r.nbChambres} ch.'),
                            if (r.sejourMinNuits > 1) _InfoPill(icon: Icons.nights_stay_outlined, label: '${r.sejourMinNuits} nuits minimum'),
                            if (r.reductionSemainePct > 0) _InfoPill(icon: Icons.percent_rounded, label: '−${r.reductionSemainePct} % dès 7 nuits'),
                            if (r.reductionMoisPct > 0) _InfoPill(icon: Icons.percent_rounded, label: '−${r.reductionMoisPct} % dès 28 nuits'),
                            if (r.fraisMenage > 0) _InfoPill(icon: Icons.cleaning_services_outlined, label: 'Ménage ${ResidenceCard.prix(r.fraisMenage, r.devise)}'),
                          ]),
                          if (r.conditionsAnnulation != null) ...[
                            const SizedBox(height: 10),
                            Text('Annulation : ${r.conditionsAnnulation}', style: Theme.of(context).textTheme.bodyMedium),
                          ],
                          if ((r.regles ?? '').isNotEmpty) ...[
                            const SizedBox(height: 10),
                            Text('Règlement intérieur', style: Theme.of(context).textTheme.titleSmall),
                            Text(r.regles!, style: Theme.of(context).textTheme.bodyMedium),
                          ],
                          const SizedBox(height: 24),
                          // ── Autour du logement (OpenStreetMap) ──
                          FutureBuilder<Map<String, dynamic>>(
                            future: _autour,
                            builder: (context, snap) {
                              final proches = (snap.data?['plus_proches'] as Map?)?.cast<String, dynamic>() ?? {};
                              if (proches.isEmpty) return const SizedBox.shrink();
                              const libelles = {
                                'ecole': ('🏫', 'École'), 'sante': ('🏥', 'Santé'), 'marche': ('🛒', 'Marché'),
                                'commerce': ('🏬', 'Commerce'), 'transport': ('🚌', 'Transport'), 'banque': ('🏦', 'Banque'),
                                'lieu_culte': ('⛪', 'Lieu de culte'), 'securite': ('👮', 'Sécurité'),
                                'administration': ('🏛️', 'Administration'), 'loisirs': ('🌳', 'Loisirs'),
                              };
                              return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                                Text('Autour du logement', style: Theme.of(context).textTheme.titleMedium),
                                const SizedBox(height: 6),
                                ...proches.entries.map((e) {
                                  final p = e.value as Map<String, dynamic>;
                                  final lib = libelles[e.key] ?? ('📍', e.key);
                                  final dm = (p['distance_m'] as num).toInt();
                                  return ListTile(
                                    dense: true,
                                    contentPadding: EdgeInsets.zero,
                                    leading: Text(lib.$1, style: const TextStyle(fontSize: 20)),
                                    title: Text('${lib.$2} · ${p['nom']}', maxLines: 1, overflow: TextOverflow.ellipsis),
                                    trailing: Text(dm >= 1000 ? '${(dm / 1000).toStringAsFixed(1).replaceAll('.', ',')} km' : '$dm m'),
                                  );
                                }),
                                Text('© contributeurs OpenStreetMap', style: Theme.of(context).textTheme.bodySmall),
                                const SizedBox(height: 24),
                              ]);
                            },
                          ),
                          Text('Localisation', style: Theme.of(context).textTheme.titleMedium),
                          const SizedBox(height: 10),
                          SizedBox(
                            height: 180,
                            child: (r.latitude == 0 && r.longitude == 0)
                                ? Container(
                                    decoration: BoxDecoration(
                                      color: ReziTokens.surface2,
                                      borderRadius: BorderRadius.circular(ReziTokens.radiusLg),
                                    ),
                                    alignment: Alignment.center,
                                    child: Column(
                                      mainAxisSize: MainAxisSize.min,
                                      children: [
                                        const Icon(Icons.location_off_outlined, color: ReziTokens.textMuted),
                                        const SizedBox(height: 6),
                                        Text('Position non disponible', style: Theme.of(context).textTheme.bodyMedium),
                                      ],
                                    ),
                                  )
                                : ClipRRect(
                                    borderRadius: BorderRadius.circular(ReziTokens.radiusLg),
                                    child: FlutterMap(
                                      options: MapOptions(
                                        initialCenter: LatLng(r.latitude, r.longitude),
                                        initialZoom: 14,
                                        interactionOptions: const InteractionOptions(
                                          flags: InteractiveFlag.pinchZoom | InteractiveFlag.drag,
                                        ),
                                      ),
                                      children: [
                                        TileLayer(
                                          urlTemplate: 'https://basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png',
                                          userAgentPackageName: 'com.orange.rezi',
                                          errorTileCallback: (tile, error, stackTrace) {},
                                        ),
                                        MarkerLayer(markers: [
                                          Marker(
                                            point: LatLng(r.latitude, r.longitude),
                                            width: 34, height: 34,
                                            child: const ReziLogoBadge(size: 30),
                                          ),
                                        ]),
                                      ],
                                    ),
                                  ),
                          ),
                          const SizedBox(height: 24),
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Text('Avis', style: Theme.of(context).textTheme.titleMedium),
                            ],
                          ),
                          const SizedBox(height: 10),
                          FutureBuilder<List<Avis>>(
                            future: _api.fetchAvis(r.id),
                            builder: (context, avisSnap) {
                              final avis = avisSnap.data ?? [];
                              if (avisSnap.connectionState == ConnectionState.waiting) {
                                return const SizedBox(height: 40, child: Center(child: CircularProgressIndicator()));
                              }
                              if (avis.isEmpty) {
                                return Text('Aucun avis pour l\'instant.', style: Theme.of(context).textTheme.bodyMedium);
                              }
                              return Column(
                                children: avis.map((a) => Container(
                                  margin: const EdgeInsets.only(bottom: 10),
                                  padding: const EdgeInsets.all(12),
                                  decoration: BoxDecoration(
                                    color: Theme.of(context).colorScheme.surfaceContainerHighest,
                                    borderRadius: BorderRadius.circular(ReziTokens.radiusMd),
                                  ),
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Row(children: [
                                        ReziAvatar(initials: a.auteur.isNotEmpty ? a.auteur[0] : '?', size: 26),
                                        const SizedBox(width: 8),
                                        Text(a.auteur, style: Theme.of(context).textTheme.titleMedium),
                                        const Spacer(),
                                        Row(children: List.generate(5, (i) => Icon(
                                          i < a.note ? Icons.star_rounded : Icons.star_border_rounded,
                                          size: 13, color: ReziTokens.accent,
                                        ))),
                                      ]),
                                      const SizedBox(height: 6),
                                      Text(a.commentaire, style: Theme.of(context).textTheme.bodyMedium),
                                    ],
                                  ),
                                )).toList(),
                              );
                            },
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
              // ── Icônes flottantes (retour, partage, favori) sur l'image ──
              Positioned(
                top: 50, left: 16, right: 16,
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    ReziGhostIconButton(
                      icon: Icons.arrow_back_ios_new_rounded,
                      onTap: () => Navigator.of(context).pop(),
                    ),
                    Row(
                      children: [
                        ReziGhostIconButton(
                          icon: _favori ? Icons.favorite_rounded : Icons.favorite_border_rounded,
                          iconColor: _favori ? ReziTokens.danger : ReziTokens.primary,
                          onTap: _basculerFavori,
                          animateScale: _favori,
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              // ── Pilule de réservation flottante, façon référence détail ──
              Positioned(
                left: 20, right: 20, bottom: 20,
                child: FutureBuilder<Residence>(
                  future: _future,
                  builder: (context, snap) {
                    if (!snap.hasData) return const SizedBox.shrink();
                    final r = snap.data!;
                    return Container(
                      padding: const EdgeInsets.fromLTRB(20, 12, 8, 12),
                      decoration: BoxDecoration(
                        color: const Color(0xFF1B2A22),
                        borderRadius: BorderRadius.circular(ReziTokens.radiusPill),
                        boxShadow: [BoxShadow(color: Colors.black.withValues(alpha: 0.25), blurRadius: 24, offset: const Offset(0, 8))],
                      ),
                      child: Row(
                        children: [
                          Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              TweenAnimationBuilder<double>(
                                tween: Tween(begin: 0, end: r.prix),
                                duration: const Duration(milliseconds: 900),
                                curve: Curves.easeOutCubic,
                                builder: (context, value, child) => Text(
                                  '${value.toStringAsFixed(0)} FCFA',
                                  style: const TextStyle(color: Colors.white, fontSize: 16, fontWeight: FontWeight.w800),
                                ),
                              ),
                              const Text('par nuit', style: TextStyle(color: Colors.white60, fontSize: 10)),
                            ],
                          ),
                          const SizedBox(width: 12),
                          Container(width: 1, height: 28, color: Colors.white24),
                          Expanded(
                            child: Padding(
                              padding: const EdgeInsets.symmetric(horizontal: 12),
                              child: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  const Icon(Icons.calendar_today_rounded, size: 14, color: Colors.white70),
                                  const SizedBox(width: 6),
                                  Flexible(
                                    child: Text(widget.dates == null ? 'Choisir les dates' : '${DateFormat('d MMM', 'fr_FR').format(widget.dates!.start)} → ${DateFormat('d MMM', 'fr_FR').format(widget.dates!.end)}',
                                        style: const TextStyle(color: Colors.white70, fontSize: 11, fontWeight: FontWeight.w600),
                                        overflow: TextOverflow.ellipsis),
                                  ),
                                ],
                              ),
                            ),
                          ),
                          ReziCircleActionButton(
                            icon: Icons.arrow_forward_rounded,
                            onPressed: r.disponible ? () => _reserver(context, r) : null,
                          ),
                        ],
                      ),
                    );
                  },
                ),
              ),
            ],
          ),
          );
        },
      ),
    );
  }
}

class _InfoPill extends StatelessWidget {
  final IconData icon;
  final String label;
  final Color? color;
  const _InfoPill({required this.icon, required this.label, this.color});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(
        color: Theme.of(context).colorScheme.surfaceContainerHighest,
        borderRadius: BorderRadius.circular(999),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 15, color: color ?? ReziTokens.accent),
          const SizedBox(width: 6),
          Text(label, style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: color)),
        ],
      ),
    );
  }
}
