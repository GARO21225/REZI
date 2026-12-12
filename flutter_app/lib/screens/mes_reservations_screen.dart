import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../models/extra_models.dart';
import '../services/api_service.dart';
import '../theme/rezi_theme.dart';

class MesReservationsScreen extends StatefulWidget {
  const MesReservationsScreen({super.key});

  @override
  State<MesReservationsScreen> createState() => _MesReservationsScreenState();
}

class _MesReservationsScreenState extends State<MesReservationsScreen> {
  final _api = ApiService();
  late Future<List<Reservation>> _future;
  final _df = DateFormat('dd/MM/yyyy');

  @override
  void initState() {
    super.initState();
    _future = _api.mesReservations();
  }

  static const _libelles = {
    'en_attente': 'En attente', 'confirmee': 'Confirmée', 'refusee': 'Refusée', 'annulee': 'Annulée', 'terminee': 'Terminée',
  };

  String _f(num v) => '${NumberFormat.decimalPattern('fr_FR').format(v.round())} FCFA';

  /// Annulation : le montant remboursable (conditions de l'hôte) est affiché AVANT de confirmer.
  Future<void> _annuler(Reservation r) async {
    try {
      final a = await _api.apercuAnnulation(r.id);
      if (!mounted) return;
      final ok = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Annuler cette réservation ?'),
          content: Text('Conditions : ${a['conditions']}\n\n'
              'Remboursable aujourd\'hui : ${_f(a['montant_remboursable'] as num)} sur ${_f(a['montant_total'] as num)}.'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Garder')),
            TextButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Annuler la réservation')),
          ],
        ),
      );
      if (ok != true) return;
      final res = await _api.annulerReservation(r.id);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('Réservation annulée — remboursable : ${_f(res.montantRemboursable ?? 0)}')));
      setState(() => _future = _api.mesReservations());
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString().replaceFirst('Exception: ', ''))));
    }
  }

  Color _statutColor(String statut) {
    switch (statut) {
      case 'confirmee':
        return ReziTokens.success;
      case 'refusee':
      case 'annulee':
        return ReziTokens.danger;
      default:
        return ReziTokens.accent;
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Mes réservations')),
      body: FutureBuilder<List<Reservation>>(
        future: _future,
        builder: (context, snap) {
          if (snap.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          final items = snap.data ?? [];
          if (items.isEmpty) {
            return const Center(child: Text('Aucune réservation.'));
          }
          return ListView.separated(
            padding: const EdgeInsets.fromLTRB(12, 12, 12, 100),
            itemCount: items.length,
            separatorBuilder: (_, __) => const SizedBox(height: 10),
            itemBuilder: (context, i) {
              final r = items[i];
              return Card(
                child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Row(
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(r.residenceTitre, style: Theme.of(context).textTheme.titleMedium),
                            const SizedBox(height: 4),
                            Text('${_df.format(r.dateDebut)} → ${_df.format(r.dateFin)}',
                                style: Theme.of(context).textTheme.bodyMedium),
                            Text('${r.nbPersonnes} voyageur${r.nbPersonnes > 1 ? 's' : ''}'
                                '${r.detailPrix != null ? ' · ${r.detailPrix!['nuits']} nuit(s)' : ''}',
                                style: Theme.of(context).textTheme.bodySmall),
                            const SizedBox(height: 4),
                            Text(_f(r.montant),
                                style: Theme.of(context).textTheme.titleMedium
                                    ?.copyWith(color: ReziTokens.accent)),
                            if (r.detailPrix != null && ((r.detailPrix!['reduction'] ?? 0) as num) > 0)
                              Text('dont réduction −${_f(r.detailPrix!['reduction'] as num)}', style: Theme.of(context).textTheme.bodySmall),
                            if (r.detailPrix != null && ((r.detailPrix!['frais_menage'] ?? 0) as num) > 0)
                              Text('dont ménage ${_f(r.detailPrix!['frais_menage'] as num)}', style: Theme.of(context).textTheme.bodySmall),
                            if (r.montantRemboursable != null)
                              Text('Remboursable : ${_f(r.montantRemboursable!)}', style: Theme.of(context).textTheme.bodySmall),
                            if (r.annulable)
                              Align(
                                alignment: Alignment.centerLeft,
                                child: TextButton(
                                  style: TextButton.styleFrom(foregroundColor: ReziTokens.danger, padding: EdgeInsets.zero),
                                  onPressed: () => _annuler(r),
                                  child: const Text('Annuler'),
                                ),
                              ),
                          ],
                        ),
                      ),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                        decoration: BoxDecoration(
                          color: _statutColor(r.statut).withValues(alpha: 0.15),
                          borderRadius: BorderRadius.circular(ReziTokens.radiusSm),
                        ),
                        child: Text(
                          _libelles[r.statut] ?? r.statut,
                          style: TextStyle(color: _statutColor(r.statut), fontSize: 11, fontWeight: FontWeight.w700),
                        ),
                      ),
                    ],
                  ),
                ),
              );
            },
          );
        },
      ),
    );
  }
}
