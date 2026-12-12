import 'package:flutter/material.dart';
import 'package:cached_network_image/cached_network_image.dart';
import '../models/residence.dart';
import '../theme/rezi_theme.dart';

/// Card éditoriale minimaliste, façon référence : pas de cadre, photo pleine,
/// pastille note en haut à gauche, titre + sous-titre en dessous.
/// Carte d'annonce façon plateformes de réservation : grande photo, favori, étiquettes réelles
/// (« Instantanée », « Indisponible »), puis titre + note (ou « Nouveau »), lieu, caractéristiques et prix.
class ResidenceCard extends StatelessWidget {
  final Residence residence;
  final VoidCallback onTap;
  final bool isFavori;
  final ValueChanged<bool>? onToggleFavori;
  final double photoAspectRatio;
  /// Nombre de nuits choisies dans la recherche : affiche le total indicatif du séjour.
  final int nuits;

  const ResidenceCard({
    super.key,
    required this.residence,
    required this.onTap,
    this.isFavori = false,
    this.onToggleFavori,
    this.photoAspectRatio = 1.0,
    this.nuits = 0,
  });

  static String prix(double v, [String devise = 'XOF']) {
    final s = v.round().toString().replaceAllMapped(RegExp(r'\B(?=(\d{3})+(?!\d))'), (_) => '\u202f');
    return devise == 'XOF' ? '$s FCFA' : '$s $devise';
  }

  Widget _etiquette(String texte, {IconData? icone}) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
        decoration: BoxDecoration(
          color: Colors.white.withValues(alpha: 0.95),
          borderRadius: BorderRadius.circular(ReziTokens.radiusPill),
          boxShadow: [BoxShadow(color: Colors.black.withValues(alpha: 0.12), blurRadius: 4)],
        ),
        child: Row(mainAxisSize: MainAxisSize.min, children: [
          if (icone != null) ...[Icon(icone, size: 13, color: ReziTokens.accent), const SizedBox(width: 3)],
          Text(texte, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: ReziTokens.text)),
        ]),
      );

  /// Libellé lisible d'un type de logement (l'API renvoie « hotel », « villa »…).
  static String libelleType(String t) => const {
        'hotel': 'Hôtel', 'appartement': 'Appartement', 'maison': 'Maison', 'villa': 'Villa', 'studio': 'Studio',
        'chambre': 'Chambre', 'duplex': 'Duplex',
      }[t] ?? (t.isEmpty ? 'Logement' : '${t[0].toUpperCase()}${t.substring(1)}');

  @override
  Widget build(BuildContext context) {
    final r = residence;
    final muted = Theme.of(context).textTheme.bodyMedium;
    return Semantics(
      button: true,
      label: r.titre,
      child: GestureDetector(
        onTap: onTap,
        behavior: HitTestBehavior.opaque,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            AspectRatio(
              aspectRatio: photoAspectRatio,
              child: Stack(
                fit: StackFit.expand,
                children: [
                  ClipRRect(
                    borderRadius: BorderRadius.circular(ReziTokens.radiusMd),
                    child: Hero(
                      tag: 'residence-photo-${r.id}',
                      child: r.photos.isNotEmpty
                          ? CachedNetworkImage(
                              imageUrl: r.photos.first,
                              fit: BoxFit.cover,
                              placeholder: (_, __) => const _ShimmerBox(),
                              errorWidget: (_, __, ___) => Container(
                                color: ReziTokens.surface2,
                                child: const Icon(Icons.home_outlined, color: ReziTokens.textMuted, size: 40),
                              ),
                            )
                          : Container(
                              color: ReziTokens.surface2,
                              child: const Icon(Icons.home_outlined, color: ReziTokens.textMuted, size: 40),
                            ),
                    ),
                  ),
                  if (!r.disponible) Positioned(top: 12, left: 12, child: _etiquette('Indisponible')),
                  if (r.reservationInstantanee) Positioned(bottom: 12, left: 12, child: _etiquette('Instantanée', icone: Icons.bolt_rounded)),
                  if (r.photos.length > 1)
                    Positioned(
                      bottom: 12, right: 12,
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                        decoration: BoxDecoration(color: Colors.black54, borderRadius: BorderRadius.circular(ReziTokens.radiusPill)),
                        child: Text('1 / ${r.photos.length}', style: const TextStyle(color: Colors.white, fontSize: 11)),
                      ),
                    ),
                  // ── Favori : zone tactile de 44 px ──
                  if (onToggleFavori != null)
                    Positioned(
                      top: 4, right: 4,
                      child: IconButton(
                        tooltip: isFavori ? 'Retirer des favoris' : 'Ajouter aux favoris',
                        onPressed: () => onToggleFavori!.call(!isFavori),
                        icon: Container(
                          width: 34, height: 34,
                          decoration: BoxDecoration(
                            color: Colors.white.withValues(alpha: 0.92), shape: BoxShape.circle,
                            boxShadow: [BoxShadow(color: Colors.black.withValues(alpha: 0.15), blurRadius: 4)],
                          ),
                          child: Icon(isFavori ? Icons.favorite_rounded : Icons.favorite_border_rounded,
                              size: 18, color: isFavori ? const Color(0xFFE11D48) : ReziTokens.text),
                        ),
                      ),
                    ),
                ],
              ),
            ),
            const SizedBox(height: 10),
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Text(r.titre, maxLines: 1, overflow: TextOverflow.ellipsis,
                      style: Theme.of(context).textTheme.titleMedium),
                ),
                const SizedBox(width: 8),
                Text(
                  r.nbAvis > 0 ? '★ ${r.note!.toStringAsFixed(1).replaceAll('.', ',')} (${r.nbAvis})' : 'Nouveau',
                  style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: ReziTokens.text),
                ),
              ],
            ),
            if (r.lieu.isNotEmpty || (r.adresse ?? '').isNotEmpty)
              Text(r.lieu.isNotEmpty ? r.lieu : r.adresse!, maxLines: 1, overflow: TextOverflow.ellipsis, style: muted),
            Text('${libelleType(r.type)} · ${r.capacite} voyageur${r.capacite > 1 ? 's' : ''} · ${r.nbChambres} ch.',
                maxLines: 1, overflow: TextOverflow.ellipsis, style: muted),
            const SizedBox(height: 4),
            Text.rich(TextSpan(children: [
              TextSpan(text: prix(r.prix, r.devise), style: const TextStyle(fontWeight: FontWeight.w700, color: ReziTokens.text)),
              const TextSpan(text: ' nuit', style: TextStyle(color: ReziTokens.text)),
              if (nuits > 0)
                TextSpan(
                  text: ' · ${prix(r.prix * nuits, r.devise)} pour $nuits nuit${nuits > 1 ? 's' : ''}',
                  style: const TextStyle(color: ReziTokens.textMuted, decoration: TextDecoration.underline),
                ),
            ]), style: const TextStyle(fontSize: 14)),
          ],
        ),
      ),
    );
  }
}

class _ShimmerBox extends StatefulWidget {
  const _ShimmerBox();
  @override
  State<_ShimmerBox> createState() => _ShimmerBoxState();
}

class _ShimmerBoxState extends State<_ShimmerBox> with SingleTickerProviderStateMixin {
  late final AnimationController _ctrl = AnimationController(
    vsync: this, duration: const Duration(milliseconds: 1400),
  )..repeat();

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _ctrl,
      builder: (context, child) => ShaderMask(
        blendMode: BlendMode.srcATop,
        shaderCallback: (bounds) {
          final dx = bounds.width * 2 * _ctrl.value - bounds.width * 0.5;
          return LinearGradient(
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
            colors: const [ReziTokens.surface2, Colors.white, ReziTokens.surface2],
            stops: const [0.35, 0.5, 0.65],
            transform: _SlideGradient(dx),
          ).createShader(bounds);
        },
        child: Container(color: ReziTokens.surface2),
      ),
    );
  }
}

class _SlideGradient extends GradientTransform {
  final double dx;
  const _SlideGradient(this.dx);
  @override
  Matrix4? transform(Rect bounds, {TextDirection? textDirection}) => Matrix4.translationValues(dx, 0, 0);
}

/// Fait apparaître son enfant en fondu + léger glissement, avec un délai
/// proportionnel à [index] — donne l'effet d'entrée "en cascade" à une grille.
class StaggeredEntrance extends StatefulWidget {
  final int index;
  final Widget child;
  const StaggeredEntrance({super.key, required this.index, required this.child});

  @override
  State<StaggeredEntrance> createState() => _StaggeredEntranceState();
}

class _StaggeredEntranceState extends State<StaggeredEntrance> {
  bool _visible = false;

  @override
  void initState() {
    super.initState();
    Future.delayed(Duration(milliseconds: 60 * (widget.index % 10)), () {
      if (mounted) setState(() => _visible = true);
    });
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedOpacity(
      opacity: _visible ? 1 : 0,
      duration: const Duration(milliseconds: 380),
      curve: Curves.easeOut,
      child: AnimatedSlide(
        offset: _visible ? Offset.zero : const Offset(0, 0.08),
        duration: const Duration(milliseconds: 380),
        curve: Curves.easeOutCubic,
        child: widget.child,
      ),
    );
  }
}
