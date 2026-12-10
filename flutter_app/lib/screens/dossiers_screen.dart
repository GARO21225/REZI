import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../models/pro_models.dart';
import '../services/api_service.dart';
import '../theme/rezi_theme.dart';

/// Dossiers de transaction (achat, vente, location) où l'utilisateur est participant :
/// avancement étape par étape, validation de SES étapes, documents visibles et discussion.
class MesDossiersScreen extends StatefulWidget {
  const MesDossiersScreen({super.key});

  @override
  State<MesDossiersScreen> createState() => _MesDossiersScreenState();
}

class _MesDossiersScreenState extends State<MesDossiersScreen> {
  final _api = ApiService();
  late Future<List<DossierResume>> _future = _api.mesDossiers();

  Future<void> _recharger() async {
    setState(() {
      _future = _api.mesDossiers();
    });
    await _future;
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Mes dossiers')),
      body: FutureBuilder<List<DossierResume>>(
        future: _future,
        builder: (context, snap) {
          if (snap.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            return _Erreur(message: snap.error.toString(), onRetry: _recharger);
          }
          final items = snap.data ?? [];
          if (items.isEmpty) {
            return const _Vide(
              icone: Icons.folder_open_outlined,
              texte: 'Aucun dossier pour le moment.\nQuand une offre est acceptée, le dossier apparaît ici.',
            );
          }
          return RefreshIndicator(
            onRefresh: _recharger,
            child: ListView.separated(
              padding: const EdgeInsets.fromLTRB(12, 12, 12, 100),
              itemCount: items.length,
              separatorBuilder: (_, __) => const SizedBox(height: 10),
              itemBuilder: (context, i) {
                final d = items[i];
                return Card(
                  child: InkWell(
                    borderRadius: BorderRadius.circular(ReziTokens.radiusMd),
                    onTap: () async {
                      await Navigator.of(context)
                          .push(MaterialPageRoute(builder: (_) => DossierScreen(id: d.id, reference: d.reference)));
                      _recharger();
                    },
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(children: [
                            Expanded(
                              child:
                                  Text(d.reference, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
                            ),
                            ReziStatusPill(
                                label: libellesStatutsDossier[d.statut] ?? d.statut, color: _couleur(d.statut)),
                          ]),
                          const SizedBox(height: 6),
                          Text('Mon rôle : ${d.mesRoles.map((r) => libellesRoles[r] ?? r).join(', ')}',
                              style: const TextStyle(color: ReziTokens.textMuted, fontSize: 13)),
                          const SizedBox(height: 10),
                          _Progression(pct: d.progression),
                        ],
                      ),
                    ),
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

Color _couleur(String statut) => switch (statut) {
      'finalisee' => ReziTokens.success,
      'annulee' => ReziTokens.danger,
      'suspendue' => ReziTokens.textMuted,
      _ => ReziTokens.primary,
    };

class _Progression extends StatelessWidget {
  final int pct;
  const _Progression({required this.pct});

  @override
  Widget build(BuildContext context) {
    return Row(children: [
      Expanded(
        child: ClipRRect(
          borderRadius: BorderRadius.circular(ReziTokens.radiusPill),
          child: LinearProgressIndicator(
            value: pct / 100,
            minHeight: 8,
            backgroundColor: ReziTokens.surface2,
            color: ReziTokens.primary,
            semanticsLabel: 'Avancement du dossier',
            semanticsValue: '$pct %',
          ),
        ),
      ),
      const SizedBox(width: 10),
      Text('$pct %', style: const TextStyle(fontWeight: FontWeight.w600)),
    ]);
  }
}

/// Détail d'un dossier : onglets Étapes / Documents / Discussion.
class DossierScreen extends StatefulWidget {
  final int id;
  final String reference;
  const DossierScreen({super.key, required this.id, required this.reference});

  @override
  State<DossierScreen> createState() => _DossierScreenState();
}

class _DossierScreenState extends State<DossierScreen> {
  final _api = ApiService();
  Dossier? _dossier;
  Object? _erreur;
  bool _envoi = false;

  @override
  void initState() {
    super.initState();
    _charger();
  }

  Future<void> _charger() async {
    try {
      final d = await _api.dossier(widget.id);
      if (mounted) {
        setState(() {
          _dossier = d;
          _erreur = null;
        });
      }
    } catch (e) {
      if (mounted) setState(() => _erreur = e);
    }
  }

  Future<void> _valider(EtapeDossier e) async {
    final commentaire = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Valider « ${e.libelle} »'),
        content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          if (e.documentsRequis.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: Text('Documents requis : ${e.documentsRequis.join(', ')}',
                  style: const TextStyle(color: ReziTokens.textMuted, fontSize: 13)),
            ),
          TextField(
            controller: commentaire,
            maxLines: 3,
            decoration: const InputDecoration(labelText: 'Commentaire (facultatif)'),
          ),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Annuler')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Valider')),
        ],
      ),
    );
    if (ok != true) return;
    setState(() => _envoi = true);
    try {
      final d = await _api.validerEtape(widget.id, e.code,
          commentaire: commentaire.text.trim().isEmpty ? null : commentaire.text.trim());
      if (mounted) setState(() => _dossier = d);
    } catch (err) {
      _message(err.toString().replaceFirst('Exception: ', ''));
    } finally {
      if (mounted) setState(() => _envoi = false);
    }
  }

  void _message(String m) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(m)));
  }

  @override
  Widget build(BuildContext context) {
    final d = _dossier;
    return DefaultTabController(
      length: 3,
      child: Scaffold(
        appBar: AppBar(
          title: Text(widget.reference),
          bottom: const TabBar(tabs: [Tab(text: 'Étapes'), Tab(text: 'Documents'), Tab(text: 'Discussion')]),
        ),
        body: _erreur != null
            ? _Erreur(message: _erreur.toString(), onRetry: _charger)
            : d == null
                ? const Center(child: CircularProgressIndicator())
                : TabBarView(children: [
                    _etapes(d),
                    _documents(d),
                    _DiscussionDossier(
                        id: d.id, lectureSeule: d.mesRoles.length == 1 && d.mesRoles.first == 'plateforme'),
                  ]),
      ),
    );
  }

  Widget _etapes(Dossier d) {
    return RefreshIndicator(
      onRefresh: _charger,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 40),
        children: [
          if (d.bienTitre != null) Text(d.bienTitre!, style: Theme.of(context).textTheme.titleMedium),
          if (d.montant != null)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text('${NumberFormat.decimalPattern('fr_FR').format(d.montant)} ${d.devise ?? ''}',
                  style: const TextStyle(color: ReziTokens.textMuted)),
            ),
          const SizedBox(height: 12),
          _Progression(pct: d.progression),
          const SizedBox(height: 8),
          Text(
              'Participants : ${d.participants.map((p) => '${p.nom} (${libellesRoles[p.role] ?? p.role})').join(' · ')}',
              style: const TextStyle(color: ReziTokens.textMuted, fontSize: 12)),
          const SizedBox(height: 16),
          for (final e in d.etapes) _ligneEtape(e),
          const SizedBox(height: 12),
          const Text(
            'REZI coordonne le dossier ; les actes restent établis et signés par les professionnels concernés '
            '(notaire, géomètre, banque…).',
            style: TextStyle(color: ReziTokens.textMuted, fontSize: 12),
          ),
        ],
      ),
    );
  }

  Widget _ligneEtape(EtapeDossier e) {
    final (icone, couleur) = switch (e.statut) {
      'validee' => (Icons.check_circle, ReziTokens.success),
      'sautee' => (Icons.remove_circle_outline, ReziTokens.textMuted),
      'en_cours' => (Icons.radio_button_checked, ReziTokens.primary),
      _ => (Icons.radio_button_unchecked, ReziTokens.border),
    };
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: e.statut == 'en_cours' ? ReziTokens.primarySoft : ReziTokens.surface,
          borderRadius: BorderRadius.circular(ReziTokens.radiusSm),
          border: Border.all(color: ReziTokens.border),
        ),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Icon(icone, color: couleur, size: 22),
          const SizedBox(width: 10),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('${e.ordre}. ${e.libelle}', style: const TextStyle(fontWeight: FontWeight.w600)),
              const SizedBox(height: 2),
              Text(
                'Validée par : ${libellesRoles[e.validateur] ?? e.validateur}'
                '${e.facultative ? ' · facultative' : ''}'
                '${e.valideeLe != null ? ' · le ${DateFormat('dd/MM/yyyy').format(e.valideeLe!)}' : ''}',
                style: const TextStyle(color: ReziTokens.textMuted, fontSize: 12),
              ),
              if (e.jePeuxValider)
                Padding(
                  padding: const EdgeInsets.only(top: 8),
                  child: FilledButton.icon(
                    onPressed: _envoi ? null : () => _valider(e),
                    icon: const Icon(Icons.check, size: 18),
                    label: const Text('Valider cette étape'),
                    style: FilledButton.styleFrom(minimumSize: const Size(0, 44)),
                  ),
                ),
            ]),
          ),
        ]),
      ),
    );
  }

  Widget _documents(Dossier d) {
    if (d.documents.isEmpty) {
      return const _Vide(icone: Icons.description_outlined, texte: 'Aucun document visible pour votre rôle.');
    }
    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        for (final doc in d.documents)
          ListTile(
            leading: const Icon(Icons.description_outlined),
            title: Text(doc.nom),
            subtitle: Text(doc.type.replaceAll('_', ' ')),
          ),
        const Padding(
          padding: EdgeInsets.all(12),
          child: Text('Les documents s\'ouvrent depuis REZI Web Pro (accès contrôlé selon votre rôle).',
              style: TextStyle(color: ReziTokens.textMuted, fontSize: 12)),
        ),
      ],
    );
  }
}

class _DiscussionDossier extends StatefulWidget {
  final int id;
  final bool lectureSeule;
  const _DiscussionDossier({required this.id, required this.lectureSeule});

  @override
  State<_DiscussionDossier> createState() => _DiscussionDossierState();
}

class _DiscussionDossierState extends State<_DiscussionDossier> with AutomaticKeepAliveClientMixin {
  final _api = ApiService();
  final _saisie = TextEditingController();
  List<MessageDossier>? _messages;
  bool _envoi = false;

  @override
  bool get wantKeepAlive => true;

  @override
  void initState() {
    super.initState();
    _charger();
  }

  @override
  void dispose() {
    _saisie.dispose();
    super.dispose();
  }

  Future<void> _charger() async {
    try {
      final m = await _api.messagesDossier(widget.id);
      if (mounted) setState(() => _messages = m);
    } catch (e) {
      if (mounted) setState(() => _messages = const []);
    }
  }

  Future<void> _envoyer() async {
    final texte = _saisie.text.trim();
    if (texte.isEmpty) return;
    setState(() => _envoi = true);
    try {
      await _api.ecrireDossier(widget.id, texte);
      _saisie.clear();
      await _charger();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.toString().replaceFirst('Exception: ', ''))));
      }
    } finally {
      if (mounted) setState(() => _envoi = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    final m = _messages;
    return Column(children: [
      Expanded(
        child: m == null
            ? const Center(child: CircularProgressIndicator())
            : RefreshIndicator(
                onRefresh: _charger,
                child: ListView.builder(
                  padding: const EdgeInsets.all(12),
                  itemCount: m.length,
                  itemBuilder: (context, i) {
                    final x = m[i];
                    return Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Container(
                        padding: const EdgeInsets.all(10),
                        decoration: BoxDecoration(
                          color: x.systeme ? ReziTokens.surface2 : ReziTokens.surface,
                          borderRadius: BorderRadius.circular(ReziTokens.radiusSm),
                          border: Border.all(color: ReziTokens.border),
                        ),
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text(
                            '${x.auteur}${x.date != null ? ' · ${DateFormat('dd/MM HH:mm').format(x.date!)}' : ''}',
                            style: const TextStyle(fontSize: 11, color: ReziTokens.textMuted),
                          ),
                          const SizedBox(height: 4),
                          Text(x.contenu, style: TextStyle(fontStyle: x.systeme ? FontStyle.italic : FontStyle.normal)),
                        ]),
                      ),
                    );
                  },
                ),
              ),
      ),
      if (!widget.lectureSeule)
        SafeArea(
          top: false,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(12, 4, 8, 8),
            child: Row(children: [
              Expanded(
                child: TextField(
                  controller: _saisie,
                  minLines: 1,
                  maxLines: 4,
                  maxLength: 5000,
                  decoration: const InputDecoration(hintText: 'Message aux participants', counterText: ''),
                ),
              ),
              IconButton(
                tooltip: 'Envoyer',
                onPressed: _envoi ? null : _envoyer,
                icon: const Icon(Icons.send_rounded, color: ReziTokens.primary),
              ),
            ]),
          ),
        ),
    ]);
  }
}

class _Vide extends StatelessWidget {
  final IconData icone;
  final String texte;
  const _Vide({required this.icone, required this.texte});

  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Icon(icone, size: 48, color: ReziTokens.textMuted),
            const SizedBox(height: 12),
            Text(texte, textAlign: TextAlign.center, style: const TextStyle(color: ReziTokens.textMuted)),
          ]),
        ),
      );
}

class _Erreur extends StatelessWidget {
  final String message;
  final Future<void> Function() onRetry;
  const _Erreur({required this.message, required this.onRetry});

  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Text(message.replaceFirst('Exception: ', ''), textAlign: TextAlign.center),
            const SizedBox(height: 12),
            OutlinedButton(onPressed: onRetry, child: const Text('Réessayer')),
          ]),
        ),
      );
}
