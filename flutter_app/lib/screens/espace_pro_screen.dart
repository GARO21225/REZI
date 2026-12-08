import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../models/pro_models.dart';
import '../services/api_service.dart';
import '../theme/rezi_theme.dart';
import 'photos_bien_screen.dart';

/// Espace des agents sur le terrain : agenda des visites avec compte rendu,
/// prospects (saisie rapide, note d'appel, qualification). Le reste du CRM
/// (pipeline complet, biens, transactions) est dans REZI Web Pro.
class EspaceProScreen extends StatefulWidget {
  const EspaceProScreen({super.key});

  @override
  State<EspaceProScreen> createState() => _EspaceProScreenState();
}

class _EspaceProScreenState extends State<EspaceProScreen> {
  final _api = ApiService();
  List<Organisation>? _orgs;
  Organisation? _org;
  Object? _erreur;

  @override
  void initState() {
    super.initState();
    _chargerOrgs();
  }

  Future<void> _chargerOrgs() async {
    try {
      final o = await _api.mesOrganisations();
      if (mounted) {
        setState(() {
          _orgs = o;
          _org = o.isEmpty ? null : o.first;
          _erreur = null;
        });
      }
    } catch (e) {
      if (mounted) setState(() => _erreur = e);
    }
  }

  @override
  Widget build(BuildContext context) {
    final orgs = _orgs;
    if (_erreur != null) {
      return Scaffold(
        appBar: AppBar(title: const Text('Espace professionnel')),
        body: Center(child: Text(_erreur.toString().replaceFirst('Exception: ', ''))),
      );
    }
    if (orgs == null) {
      return Scaffold(
          appBar: AppBar(title: const Text('Espace professionnel')),
          body: const Center(child: CircularProgressIndicator()));
    }
    if (orgs.isEmpty) {
      return Scaffold(
        appBar: AppBar(title: const Text('Espace professionnel')),
        body: const Center(
          child: Padding(
            padding: EdgeInsets.all(32),
            child: Text(
              'Vous n\'êtes membre d\'aucune agence.\nLe responsable de votre agence peut vous ajouter '
              'depuis REZI Web Pro avec l\'adresse e-mail de votre compte.',
              textAlign: TextAlign.center,
              style: TextStyle(color: ReziTokens.textMuted),
            ),
          ),
        ),
      );
    }
    final org = _org!;
    return DefaultTabController(
      length: 3,
      child: Scaffold(
        appBar: AppBar(
          title: orgs.length == 1
              ? Text(org.nom)
              : DropdownButtonHideUnderline(
                  child: DropdownButton<int>(
                    value: org.id,
                    isExpanded: true,
                    items: [for (final o in orgs) DropdownMenuItem(value: o.id, child: Text(o.nom))],
                    onChanged: (id) => setState(() => _org = orgs.firstWhere((o) => o.id == id)),
                  ),
                ),
          bottom: const TabBar(tabs: [Tab(text: 'Agenda'), Tab(text: 'Prospects'), Tab(text: 'Biens')]),
        ),
        body: TabBarView(children: [
          _Agenda(key: ValueKey('agenda-${org.id}'), org: org),
          _Prospects(key: ValueKey('prospects-${org.id}'), org: org),
          BiensProListe(key: ValueKey('biens-${org.id}'), org: org),
        ]),
      ),
    );
  }
}

// ══ Agenda ══
class _Agenda extends StatefulWidget {
  final Organisation org;
  const _Agenda({super.key, required this.org});

  @override
  State<_Agenda> createState() => _AgendaState();
}

class _AgendaState extends State<_Agenda> with AutomaticKeepAliveClientMixin {
  final _api = ApiService();
  late Future<(List<RendezVous>, Map<int, ClientCrm>)> _future = _charger();

  @override
  bool get wantKeepAlive => true;

  Future<(List<RendezVous>, Map<int, ClientCrm>)> _charger() async {
    final maintenant = DateTime.now();
    final debutJour = DateTime(maintenant.year, maintenant.month, maintenant.day);
    final res = await Future.wait([
      // Une semaine en arrière : les visites passées dont le compte rendu reste à faire.
      _api.agenda(widget.org.id,
          debut: debutJour.subtract(const Duration(days: 7)), fin: debutJour.add(const Duration(days: 31))),
      _api.clientsCrm(widget.org.id),
    ]);
    final clients = {for (final c in res[1] as List<ClientCrm>) c.id: c};
    final rdvs =
        (res[0] as List<RendezVous>).where((r) => r.statut == 'planifie' || !r.debut.isBefore(debutJour)).toList();
    return (rdvs, clients);
  }

  Future<void> _recharger() async {
    setState(() {
      _future = _charger();
    });
    await _future;
  }

  Future<void> _compteRendu(RendezVous r, String client) async {
    final fait = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      builder: (_) => _FeuilleCompteRendu(org: widget.org, rdv: r, client: client),
    );
    if (fait == true) _recharger();
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    return FutureBuilder(
      future: _future,
      builder: (context, snap) {
        if (snap.connectionState == ConnectionState.waiting) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snap.hasError) {
          return Center(child: Text(snap.error.toString().replaceFirst('Exception: ', '')));
        }
        final (rdvs, clients) = snap.data!;
        if (rdvs.isEmpty) {
          return RefreshIndicator(
            onRefresh: _recharger,
            child: ListView(children: const [
              SizedBox(height: 120),
              Center(
                  child: Text('Aucun rendez-vous sur les 30 prochains jours.',
                      style: TextStyle(color: ReziTokens.textMuted))),
            ]),
          );
        }
        final jour = DateFormat('EEEE d MMMM', 'fr_FR');
        final heure = DateFormat('HH:mm');
        final maintenant = DateTime.now();
        String? jourPrecedent;
        final lignes = <Widget>[];
        for (final r in rdvs) {
          final j = jour.format(r.debut);
          if (j != jourPrecedent) {
            jourPrecedent = j;
            lignes.add(Padding(
              padding: const EdgeInsets.fromLTRB(4, 16, 4, 6),
              child: Text(j[0].toUpperCase() + j.substring(1),
                  style: const TextStyle(fontWeight: FontWeight.w700, color: ReziTokens.textMuted)),
            ));
          }
          final client = clients[r.clientId]?.nomAffiche ?? 'Client ${r.clientId}';
          final enRetard = r.statut == 'planifie' && r.debut.isBefore(maintenant);
          lignes.add(Card(
            child: ListTile(
              minVerticalPadding: 12,
              leading: CircleAvatar(
                backgroundColor: ReziTokens.primarySoft,
                child: Icon(
                    switch (r.type) {
                      'visite' => Icons.home_work_outlined,
                      'signature' => Icons.draw_outlined,
                      'appel' => Icons.phone_outlined,
                      _ => Icons.groups_outlined,
                    },
                    color: ReziTokens.primary),
              ),
              title: Text('${heure.format(r.debut)} · ${libellesTypesRdv[r.type] ?? r.type} · $client'),
              subtitle: Text([
                if (r.lieu != null && r.lieu!.isNotEmpty) r.lieu!,
                if (r.statut != 'planifie') 'Statut : ${r.statut}',
                if (enRetard) 'Compte rendu à faire',
              ].join(' · ')),
              trailing: r.statut == 'planifie'
                  ? Icon(Icons.edit_note, color: enRetard ? ReziTokens.accent : ReziTokens.textMuted)
                  : const Icon(Icons.check, color: ReziTokens.success),
              onTap: r.statut == 'planifie' && widget.org.peutEcrire ? () => _compteRendu(r, client) : null,
            ),
          ));
        }
        return RefreshIndicator(
          onRefresh: _recharger,
          child: ListView(padding: const EdgeInsets.fromLTRB(12, 0, 12, 100), children: lignes),
        );
      },
    );
  }
}

class _FeuilleCompteRendu extends StatefulWidget {
  final Organisation org;
  final RendezVous rdv;
  final String client;
  const _FeuilleCompteRendu({required this.org, required this.rdv, required this.client});

  @override
  State<_FeuilleCompteRendu> createState() => _FeuilleCompteRenduState();
}

class _FeuilleCompteRenduState extends State<_FeuilleCompteRendu> {
  final _texte = TextEditingController();
  String _statut = 'realise';
  String? _interet;
  bool _envoi = false;

  @override
  void dispose() {
    _texte.dispose();
    super.dispose();
  }

  Future<void> _enregistrer() async {
    setState(() => _envoi = true);
    try {
      await ApiService().compteRendu(widget.org.id, widget.rdv.id,
          statut: _statut,
          texte: _texte.text.trim().isEmpty ? null : _texte.text.trim(),
          interet: _statut == 'realise' ? _interet : null);
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) {
        setState(() => _envoi = false);
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.toString().replaceFirst('Exception: ', ''))));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.fromLTRB(20, 20, 20, 20 + MediaQuery.viewInsetsOf(context).bottom),
      child: SingleChildScrollView(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
          Text('Compte rendu · ${widget.client}', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 12),
          SegmentedButton<String>(
            segments: const [
              ButtonSegment(value: 'realise', label: Text('Réalisé')),
              ButtonSegment(value: 'absent', label: Text('Absent')),
              ButtonSegment(value: 'annule', label: Text('Annulé')),
            ],
            selected: {_statut},
            onSelectionChanged: (s) => setState(() => _statut = s.first),
          ),
          if (_statut == 'realise') ...[
            const SizedBox(height: 14),
            const Text('Intérêt du client'),
            const SizedBox(height: 6),
            Wrap(spacing: 8, children: [
              for (final (v, l) in const [
                ('fort', 'Fort'),
                ('moyen', 'Moyen'),
                ('faible', 'Faible'),
                ('aucun', 'Aucun')
              ])
                ChoiceChip(label: Text(l), selected: _interet == v, onSelected: (_) => setState(() => _interet = v)),
            ]),
          ],
          const SizedBox(height: 14),
          TextField(
            controller: _texte,
            maxLines: 5,
            maxLength: 10000,
            decoration: const InputDecoration(labelText: 'Notes (remarques du client, suite à donner…)'),
          ),
          const SizedBox(height: 8),
          SizedBox(
            width: double.infinity,
            child: FilledButton(
              onPressed: _envoi ? null : _enregistrer,
              style: FilledButton.styleFrom(minimumSize: const Size(0, 48)),
              child: Text(_envoi ? 'Enregistrement…' : 'Enregistrer'),
            ),
          ),
        ]),
      ),
    );
  }
}

// ══ Prospects ══
class _Prospects extends StatefulWidget {
  final Organisation org;
  const _Prospects({super.key, required this.org});

  @override
  State<_Prospects> createState() => _ProspectsState();
}

class _ProspectsState extends State<_Prospects> with AutomaticKeepAliveClientMixin {
  final _api = ApiService();
  late Future<(List<Prospect>, Map<int, ClientCrm>)> _future = _charger();

  @override
  bool get wantKeepAlive => true;

  Future<(List<Prospect>, Map<int, ClientCrm>)> _charger() async {
    final res = await Future.wait([_api.prospects(widget.org.id), _api.clientsCrm(widget.org.id)]);
    final actifs = (res[0] as List<Prospect>).where((p) => p.statut != 'converti' && p.statut != 'perdu').toList();
    return (actifs, {for (final c in res[1] as List<ClientCrm>) c.id: c});
  }

  Future<void> _recharger() async {
    setState(() {
      _future = _charger();
    });
    await _future;
  }

  Future<void> _nouveau() async {
    final ok = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      builder: (_) => _FeuilleNouveauProspect(org: widget.org),
    );
    if (ok == true) _recharger();
  }

  Future<void> _actions(Prospect p, ClientCrm? c) async {
    final ok = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      builder: (_) => _FeuilleProspect(org: widget.org, prospect: p, client: c),
    );
    if (ok == true) _recharger();
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    return Scaffold(
      backgroundColor: Colors.transparent,
      floatingActionButton: widget.org.peutEcrire
          ? FloatingActionButton.extended(
              onPressed: _nouveau, icon: const Icon(Icons.person_add_alt), label: const Text('Prospect'))
          : null,
      body: FutureBuilder(
        future: _future,
        builder: (context, snap) {
          if (snap.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            return Center(child: Text(snap.error.toString().replaceFirst('Exception: ', '')));
          }
          final (prospects, clients) = snap.data!;
          return RefreshIndicator(
            onRefresh: _recharger,
            child: prospects.isEmpty
                ? ListView(children: const [
                    SizedBox(height: 120),
                    Center(child: Text('Aucun prospect à traiter.', style: TextStyle(color: ReziTokens.textMuted))),
                  ])
                : ListView.builder(
                    padding: const EdgeInsets.fromLTRB(12, 12, 12, 120),
                    itemCount: prospects.length,
                    itemBuilder: (context, i) {
                      final p = prospects[i];
                      final c = clients[p.clientId];
                      return Card(
                        child: ListTile(
                          minVerticalPadding: 12,
                          title: Text(c?.nomAffiche ?? 'Client ${p.clientId}'),
                          subtitle: Text([
                            if (c?.telephone != null) c!.telephone!,
                            if (p.source != null) p.source!,
                            if (p.creeLe != null) DateFormat('dd/MM/yyyy').format(p.creeLe!),
                          ].join(' · ')),
                          trailing: ReziStatusPill(
                            label: libellesStatutsLead[p.statut] ?? p.statut,
                            color: p.statut == 'nouveau' ? ReziTokens.accent : ReziTokens.primary,
                          ),
                          onTap: widget.org.peutEcrire ? () => _actions(p, c) : null,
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

class _FeuilleNouveauProspect extends StatefulWidget {
  final Organisation org;
  const _FeuilleNouveauProspect({required this.org});

  @override
  State<_FeuilleNouveauProspect> createState() => _FeuilleNouveauProspectState();
}

class _FeuilleNouveauProspectState extends State<_FeuilleNouveauProspect> {
  final _form = GlobalKey<FormState>();
  final _nom = TextEditingController();
  final _prenom = TextEditingController();
  final _tel = TextEditingController();
  final _email = TextEditingController();
  final _besoin = TextEditingController();
  String _source = 'terrain';
  bool _consentement = false;
  bool _envoi = false;

  @override
  void dispose() {
    for (final c in [_nom, _prenom, _tel, _email, _besoin]) {
      c.dispose();
    }
    super.dispose();
  }

  String? _vide(TextEditingController c) => c.text.trim().isEmpty ? null : c.text.trim();

  Future<void> _enregistrer() async {
    if (!_form.currentState!.validate()) return;
    setState(() => _envoi = true);
    try {
      await ApiService().nouveauProspect(widget.org.id,
          nom: _nom.text.trim(),
          prenom: _vide(_prenom),
          telephone: _vide(_tel),
          email: _vide(_email),
          source: _source,
          message: _vide(_besoin),
          consentement: _consentement);
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) {
        setState(() => _envoi = false);
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.toString().replaceFirst('Exception: ', ''))));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.fromLTRB(20, 20, 20, 20 + MediaQuery.viewInsetsOf(context).bottom),
      child: Form(
        key: _form,
        child: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('Nouveau prospect', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 12),
            TextFormField(
              controller: _nom,
              textCapitalization: TextCapitalization.words,
              decoration: const InputDecoration(labelText: 'Nom *'),
              validator: (v) => (v ?? '').trim().isEmpty ? 'Nom obligatoire' : null,
            ),
            TextFormField(
                controller: _prenom,
                textCapitalization: TextCapitalization.words,
                decoration: const InputDecoration(labelText: 'Prénom')),
            TextFormField(
              controller: _tel,
              keyboardType: TextInputType.phone,
              decoration: const InputDecoration(labelText: 'Téléphone'),
              validator: (_) => _tel.text.trim().isEmpty && _email.text.trim().isEmpty
                  ? 'Un téléphone ou un e-mail est nécessaire'
                  : null,
            ),
            TextFormField(
                controller: _email,
                keyboardType: TextInputType.emailAddress,
                decoration: const InputDecoration(labelText: 'E-mail')),
            const SizedBox(height: 8),
            DropdownButtonFormField<String>(
              initialValue: _source,
              decoration: const InputDecoration(labelText: 'Origine'),
              items: const [
                DropdownMenuItem(value: 'terrain', child: Text('Rencontre sur le terrain')),
                DropdownMenuItem(value: 'telephone', child: Text('Appel entrant')),
                DropdownMenuItem(value: 'recommandation', child: Text('Recommandation')),
                DropdownMenuItem(value: 'panneau', child: Text('Panneau « à vendre / à louer »')),
                DropdownMenuItem(value: 'reseaux_sociaux', child: Text('Réseaux sociaux')),
              ],
              onChanged: (v) => setState(() => _source = v ?? 'terrain'),
            ),
            TextFormField(
                controller: _besoin,
                maxLines: 3,
                decoration: const InputDecoration(labelText: 'Besoin (type de bien, quartier, budget…)')),
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              value: _consentement,
              onChanged: (v) => setState(() => _consentement = v ?? false),
              title: const Text('La personne accepte d\'être recontactée'),
            ),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: _envoi ? null : _enregistrer,
                style: FilledButton.styleFrom(minimumSize: const Size(0, 48)),
                child: Text(_envoi ? 'Enregistrement…' : 'Enregistrer'),
              ),
            ),
          ]),
        ),
      ),
    );
  }
}

class _FeuilleProspect extends StatefulWidget {
  final Organisation org;
  final Prospect prospect;
  final ClientCrm? client;
  const _FeuilleProspect({required this.org, required this.prospect, this.client});

  @override
  State<_FeuilleProspect> createState() => _FeuilleProspectState();
}

class _FeuilleProspectState extends State<_FeuilleProspect> {
  final _note = TextEditingController();
  String _type = 'appel';
  bool _envoi = false;

  @override
  void dispose() {
    _note.dispose();
    super.dispose();
  }

  Future<void> _faire(Future<void> Function() action) async {
    setState(() => _envoi = true);
    try {
      await action();
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) {
        setState(() => _envoi = false);
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.toString().replaceFirst('Exception: ', ''))));
      }
    }
  }

  Future<void> _perdu() async {
    final motif = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Prospect perdu'),
        content: TextField(controller: motif, decoration: const InputDecoration(labelText: 'Motif *')),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Annuler')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Confirmer')),
        ],
      ),
    );
    if (ok == true && motif.text.trim().isNotEmpty) {
      await _faire(
          () => ApiService().statutProspect(widget.org.id, widget.prospect.id, 'perdu', motifPerte: motif.text.trim()));
    }
  }

  @override
  Widget build(BuildContext context) {
    final api = ApiService();
    final p = widget.prospect;
    return Padding(
      padding: EdgeInsets.fromLTRB(20, 20, 20, 20 + MediaQuery.viewInsetsOf(context).bottom),
      child: SingleChildScrollView(
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(widget.client?.nomAffiche ?? 'Prospect', style: Theme.of(context).textTheme.titleMedium),
          if (p.message != null && p.message!.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: Text(p.message!, style: const TextStyle(color: ReziTokens.textMuted)),
            ),
          const SizedBox(height: 14),
          const Text('Noter un échange', style: TextStyle(fontWeight: FontWeight.w600)),
          const SizedBox(height: 6),
          Wrap(spacing: 8, children: [
            for (final (v, l) in const [
              ('appel', 'Appel'),
              ('whatsapp', 'WhatsApp'),
              ('sms', 'SMS'),
              ('email', 'E-mail'),
              ('note', 'Note')
            ])
              ChoiceChip(label: Text(l), selected: _type == v, onSelected: (_) => setState(() => _type = v)),
          ]),
          TextField(controller: _note, maxLines: 3, decoration: const InputDecoration(labelText: 'Ce qui a été dit')),
          const SizedBox(height: 8),
          SizedBox(
            width: double.infinity,
            child: FilledButton(
              onPressed: _envoi
                  ? null
                  : () => _faire(() => api.noterEchange(widget.org.id,
                      clientId: p.clientId,
                      type: _type,
                      contenu: _note.text.trim().isEmpty ? null : _note.text.trim(),
                      leadId: p.id)),
              style: FilledButton.styleFrom(minimumSize: const Size(0, 48)),
              child: const Text('Enregistrer l\'échange'),
            ),
          ),
          const Divider(height: 28),
          Row(children: [
            if (p.statut != 'qualifie')
              Expanded(
                child: OutlinedButton(
                  onPressed: _envoi ? null : () => _faire(() => api.statutProspect(widget.org.id, p.id, 'qualifie')),
                  style: OutlinedButton.styleFrom(minimumSize: const Size(0, 44)),
                  child: const Text('Qualifié'),
                ),
              ),
            if (p.statut != 'qualifie') const SizedBox(width: 10),
            Expanded(
              child: OutlinedButton(
                onPressed: _envoi ? null : _perdu,
                style: OutlinedButton.styleFrom(minimumSize: const Size(0, 44), foregroundColor: ReziTokens.danger),
                child: const Text('Perdu'),
              ),
            ),
          ]),
        ]),
      ),
    );
  }
}
