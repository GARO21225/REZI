import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../models/pro_models.dart';
import '../services/api_service.dart';
import '../theme/rezi_theme.dart';

/// Mes locations : baux dont je suis locataire (ou que je gère comme propriétaire),
/// échéancier, ce qui reste à payer et les quittances disponibles.
class MesLocationsScreen extends StatefulWidget {
  const MesLocationsScreen({super.key});

  @override
  State<MesLocationsScreen> createState() => _MesLocationsScreenState();
}

class _MesLocationsScreenState extends State<MesLocationsScreen> {
  final _api = ApiService();
  late Future<List<Bail>> _future = _api.mesBaux();

  Future<void> _recharger() async {
    setState(() {
      _future = _api.mesBaux();
    });
    await _future;
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Mes locations')),
      body: FutureBuilder<List<Bail>>(
        future: _future,
        builder: (context, snap) {
          if (snap.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            return Center(child: Text(snap.error.toString().replaceFirst('Exception: ', '')));
          }
          final baux = snap.data ?? [];
          if (baux.isEmpty) {
            return const Center(
              child: Padding(
                padding: EdgeInsets.all(32),
                child: Text(
                  'Aucun bail.\nQuand votre bailleur enregistre votre bail avec l\'adresse e-mail de votre compte, '
                  'il apparaît ici.',
                  textAlign: TextAlign.center,
                  style: TextStyle(color: ReziTokens.textMuted),
                ),
              ),
            );
          }
          return RefreshIndicator(
            onRefresh: _recharger,
            child: ListView.builder(
              padding: const EdgeInsets.fromLTRB(12, 12, 12, 100),
              itemCount: baux.length,
              itemBuilder: (context, i) {
                final b = baux[i];
                return Card(
                  child: ListTile(
                    minVerticalPadding: 12,
                    title: Text(b.bienTitre ?? b.reference),
                    subtitle: Text(
                      '${montantTexte(b.loyer + b.charges, b.devise)} / mois · ${b.reference}'
                      '${b.impaye > 0 ? '\nReste à payer : ${montantTexte(b.impaye, b.devise)}' : ''}',
                    ),
                    isThreeLine: b.impaye > 0,
                    trailing: b.enRetard > 0
                        ? const ReziStatusPill(label: 'En retard', color: ReziTokens.danger)
                        : const ReziStatusPill(label: 'À jour', color: ReziTokens.success),
                    onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => BailScreen(id: b.id))),
                  ),
                );
              },
            ),
          );
        },
      ),
    );
  }
}

class BailScreen extends StatefulWidget {
  final int id;
  const BailScreen({super.key, required this.id});

  @override
  State<BailScreen> createState() => _BailScreenState();
}

class _BailScreenState extends State<BailScreen> {
  late Future<Bail> _future = ApiService().bail(widget.id);

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Mon bail')),
      body: FutureBuilder<Bail>(
        future: _future,
        builder: (context, snap) {
          if (snap.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            return Center(child: Text(snap.error.toString().replaceFirst('Exception: ', '')));
          }
          final b = snap.data!;
          final mois = DateFormat('MMMM yyyy', 'fr_FR');
          final jour = DateFormat('dd/MM/yyyy');
          return RefreshIndicator(
            onRefresh: () async {
              setState(() {
                _future = ApiService().bail(widget.id);
              });
              await _future;
            },
            child: ListView(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 40),
              children: [
                Text(b.bienTitre ?? '', style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(height: 4),
                Text('${b.reference} · bailleur : ${b.bailleurNom}',
                    style: const TextStyle(color: ReziTokens.textMuted)),
                const SizedBox(height: 16),
                Container(
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: b.impaye > 0 ? const Color(0xFFFDECEA) : ReziTokens.primarySoft,
                    borderRadius: BorderRadius.circular(ReziTokens.radiusMd),
                  ),
                  child: Text(
                    b.impaye > 0
                        ? 'Reste à payer : ${montantTexte(b.impaye, b.devise)}'
                        : 'Vous êtes à jour de vos loyers.',
                    style: const TextStyle(fontWeight: FontWeight.w600),
                  ),
                ),
                const SizedBox(height: 16),
                for (final e in b.echeances.reversed)
                  Card(
                    child: ListTile(
                      title: Text(toBeginningOfSentenceCase(mois.format(e.periode))),
                      subtitle: Text(
                        '${montantTexte(e.montantDu, b.devise)} · avant le ${jour.format(e.dateLimite)}'
                        '${e.reste > 0 && e.montantPaye > 0 ? '\nDéjà payé : ${montantTexte(e.montantPaye, b.devise)}' : ''}'
                        '${e.quittanceNumero != null ? '\nQuittance ${e.quittanceNumero}' : ''}',
                      ),
                      isThreeLine: e.quittanceNumero != null || (e.reste > 0 && e.montantPaye > 0),
                      trailing: ReziStatusPill(
                        label: libellesEcheance[e.statut] ?? e.statut,
                        color: switch (e.statut) {
                          'payee' => ReziTokens.success,
                          'en_retard' => ReziTokens.danger,
                          'partielle' => ReziTokens.accent,
                          _ => ReziTokens.textMuted,
                        },
                      ),
                    ),
                  ),
                const SizedBox(height: 12),
                const Text(
                  'Les paiements sont enregistrés par votre bailleur ou son agence à réception. '
                  'Votre quittance peut être demandée à votre bailleur, qui l\'imprime depuis REZI.',
                  style: TextStyle(color: ReziTokens.textMuted, fontSize: 12),
                ),
              ],
            ),
          );
        },
      ),
    );
  }
}
