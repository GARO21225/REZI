-- Schéma d'une base créée par Base.metadata.create_all avec les modèles d'avant la migration 006
-- (état « B » possible en production). Généré par pg_dump --schema-only, sert aux tests de migration.
CREATE TYPE public.operateurmobile AS ENUM (
    'orange_money',
    'mtn_momo',
    'wave',
    'moov_money'
);
CREATE TYPE public.statutpaiement AS ENUM (
    'en_attente',
    'initie',
    'confirme',
    'echoue',
    'rembourse'
);
CREATE TABLE public.avis (
    id integer NOT NULL,
    residence_id integer NOT NULL,
    user_id integer NOT NULL,
    reservation_id integer,
    note double precision NOT NULL,
    texte text,
    sous_notes json,
    reponse json,
    verifie boolean,
    publie boolean,
    created_at timestamp with time zone DEFAULT now()
);
CREATE SEQUENCE public.avis_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;
ALTER SEQUENCE public.avis_id_seq OWNED BY public.avis.id;
CREATE TABLE public.conversations (
    id integer NOT NULL,
    user1_id integer NOT NULL,
    user2_id integer NOT NULL,
    residence_titre character varying,
    dernier_message text,
    derniere_activite timestamp with time zone DEFAULT now(),
    created_at timestamp with time zone DEFAULT now()
);
CREATE SEQUENCE public.conversations_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;
ALTER SEQUENCE public.conversations_id_seq OWNED BY public.conversations.id;
CREATE TABLE public.favoris (
    id integer NOT NULL,
    user_id integer NOT NULL,
    residence_id integer NOT NULL,
    created_at timestamp with time zone DEFAULT now()
);
CREATE SEQUENCE public.favoris_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;
ALTER SEQUENCE public.favoris_id_seq OWNED BY public.favoris.id;
CREATE TABLE public.messages (
    id integer NOT NULL,
    conversation_id integer NOT NULL,
    sender_id integer NOT NULL,
    contenu text NOT NULL,
    lu boolean,
    created_at timestamp with time zone DEFAULT now()
);
CREATE SEQUENCE public.messages_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;
ALTER SEQUENCE public.messages_id_seq OWNED BY public.messages.id;
CREATE TABLE public.paiements (
    id integer NOT NULL,
    reservation_id integer NOT NULL,
    usager_id integer NOT NULL,
    montant double precision NOT NULL,
    montant_frais double precision,
    montant_total double precision NOT NULL,
    devise character varying,
    operateur public.operateurmobile NOT NULL,
    numero_telephone character varying NOT NULL,
    reference_externe character varying,
    reference_interne character varying,
    statut public.statutpaiement,
    message_statut text,
    callback_url character varying,
    callback_recu character varying,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone,
    confirmed_at timestamp with time zone
);
CREATE SEQUENCE public.paiements_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;
ALTER SEQUENCE public.paiements_id_seq OWNED BY public.paiements.id;
CREATE TABLE public.reservations (
    id integer NOT NULL,
    usager_id integer NOT NULL,
    residence_id integer NOT NULL,
    date_debut timestamp without time zone NOT NULL,
    date_fin timestamp without time zone NOT NULL,
    nb_personnes integer,
    prix_total double precision NOT NULL,
    statut character varying,
    message text,
    note integer,
    commentaire text,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone
);
CREATE SEQUENCE public.reservations_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;
ALTER SEQUENCE public.reservations_id_seq OWNED BY public.reservations.id;
CREATE TABLE public.residences (
    id integer NOT NULL,
    proprietaire_id integer,
    titre character varying NOT NULL,
    adresse character varying,
    ville character varying,
    commune character varying,
    quartier character varying,
    latitude double precision,
    longitude double precision,
    type_logement character varying,
    prix_par_nuit double precision,
    capacite integer,
    nb_chambres integer,
    nb_salles_bain integer,
    superficie double precision,
    description text,
    equipements json,
    disponible boolean,
    photo_facade_url character varying,
    photos_supplementaires json,
    note_moyenne double precision,
    nb_avis integer,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone
);
CREATE SEQUENCE public.residences_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;
ALTER SEQUENCE public.residences_id_seq OWNED BY public.residences.id;
CREATE TABLE public.users (
    id integer NOT NULL,
    email character varying NOT NULL,
    nom character varying NOT NULL,
    prenom character varying NOT NULL,
    telephone character varying,
    hashed_password character varying NOT NULL,
    role character varying,
    is_active boolean,
    is_verified boolean,
    carte_identite_url character varying,
    justificatif_domicile_url character varying,
    documents_verified boolean,
    fcm_token character varying,
    fcm_platform character varying,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone
);
CREATE SEQUENCE public.users_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;
ALTER SEQUENCE public.users_id_seq OWNED BY public.users.id;
ALTER TABLE ONLY public.avis ALTER COLUMN id SET DEFAULT nextval('public.avis_id_seq'::regclass);
ALTER TABLE ONLY public.conversations ALTER COLUMN id SET DEFAULT nextval('public.conversations_id_seq'::regclass);
ALTER TABLE ONLY public.favoris ALTER COLUMN id SET DEFAULT nextval('public.favoris_id_seq'::regclass);
ALTER TABLE ONLY public.messages ALTER COLUMN id SET DEFAULT nextval('public.messages_id_seq'::regclass);
ALTER TABLE ONLY public.paiements ALTER COLUMN id SET DEFAULT nextval('public.paiements_id_seq'::regclass);
ALTER TABLE ONLY public.reservations ALTER COLUMN id SET DEFAULT nextval('public.reservations_id_seq'::regclass);
ALTER TABLE ONLY public.residences ALTER COLUMN id SET DEFAULT nextval('public.residences_id_seq'::regclass);
ALTER TABLE ONLY public.users ALTER COLUMN id SET DEFAULT nextval('public.users_id_seq'::regclass);
ALTER TABLE ONLY public.avis
    ADD CONSTRAINT avis_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.conversations
    ADD CONSTRAINT conversations_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.favoris
    ADD CONSTRAINT favoris_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.messages
    ADD CONSTRAINT messages_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.paiements
    ADD CONSTRAINT paiements_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.paiements
    ADD CONSTRAINT paiements_reference_externe_key UNIQUE (reference_externe);
ALTER TABLE ONLY public.paiements
    ADD CONSTRAINT paiements_reference_interne_key UNIQUE (reference_interne);
ALTER TABLE ONLY public.reservations
    ADD CONSTRAINT reservations_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.residences
    ADD CONSTRAINT residences_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);
CREATE INDEX ix_conversations_id ON public.conversations USING btree (id);
CREATE INDEX ix_messages_id ON public.messages USING btree (id);
CREATE INDEX ix_paiements_id ON public.paiements USING btree (id);
CREATE INDEX ix_reservations_id ON public.reservations USING btree (id);
CREATE INDEX ix_residences_id ON public.residences USING btree (id);
CREATE UNIQUE INDEX ix_users_email ON public.users USING btree (email);
CREATE INDEX ix_users_id ON public.users USING btree (id);
ALTER TABLE ONLY public.avis
    ADD CONSTRAINT avis_reservation_id_fkey FOREIGN KEY (reservation_id) REFERENCES public.reservations(id);
ALTER TABLE ONLY public.avis
    ADD CONSTRAINT avis_residence_id_fkey FOREIGN KEY (residence_id) REFERENCES public.residences(id);
ALTER TABLE ONLY public.avis
    ADD CONSTRAINT avis_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);
ALTER TABLE ONLY public.conversations
    ADD CONSTRAINT conversations_user1_id_fkey FOREIGN KEY (user1_id) REFERENCES public.users(id);
ALTER TABLE ONLY public.conversations
    ADD CONSTRAINT conversations_user2_id_fkey FOREIGN KEY (user2_id) REFERENCES public.users(id);
ALTER TABLE ONLY public.favoris
    ADD CONSTRAINT favoris_residence_id_fkey FOREIGN KEY (residence_id) REFERENCES public.residences(id);
ALTER TABLE ONLY public.favoris
    ADD CONSTRAINT favoris_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);
ALTER TABLE ONLY public.messages
    ADD CONSTRAINT messages_conversation_id_fkey FOREIGN KEY (conversation_id) REFERENCES public.conversations(id);
ALTER TABLE ONLY public.messages
    ADD CONSTRAINT messages_sender_id_fkey FOREIGN KEY (sender_id) REFERENCES public.users(id);
ALTER TABLE ONLY public.paiements
    ADD CONSTRAINT paiements_reservation_id_fkey FOREIGN KEY (reservation_id) REFERENCES public.reservations(id);
ALTER TABLE ONLY public.paiements
    ADD CONSTRAINT paiements_usager_id_fkey FOREIGN KEY (usager_id) REFERENCES public.users(id);
ALTER TABLE ONLY public.reservations
    ADD CONSTRAINT reservations_residence_id_fkey FOREIGN KEY (residence_id) REFERENCES public.residences(id);
ALTER TABLE ONLY public.reservations
    ADD CONSTRAINT reservations_usager_id_fkey FOREIGN KEY (usager_id) REFERENCES public.users(id);
