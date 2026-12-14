# L'atelier de Serge : de quoi monter, contrôler et rendre une vidéo
# verticale avec HyperFrames, aligner la voix sur le texte, et capturer le
# site d'un produit. Les constructeurs de produits s'en servent aussi
# (profil « chantier », Q144) : ils y capturent leur site pour le relire, et
# y lisent les guides. Construite par Serge au premier usage
# (serge/sandbox/images.py), une fois par version de ces fichiers.
FROM node:22-bookworm

ENV DEBIAN_FRONTEND=noninteractive \
    CONTAINER=true \
    HYPERFRAMES_NO_TELEMETRY=1 \
    HYPERFRAMES_SKIP_SKILLS=1 \
    HF_HOME=/opt/atelier/modeles \
    HF_HUB_DISABLE_XET=1 \
    NODE_PATH=/usr/local/lib/node_modules \
    PATH=/opt/atelier/bin:$PATH

# Ce qu'il faut à Chrome sans écran, et les polices de secours.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        python3-venv ca-certificates curl \
        libgbm1 libnss3 libatk-bridge2.0-0 libdrm2 libxcomposite1 \
        libxdamage1 libxrandr2 libcups2 libasound2 libpangocairo-1.0-0 \
        libxshmfence1 libgtk-3-0 \
        fonts-liberation fonts-noto-color-emoji fonts-dejavu-core fontconfig \
    && rm -rf /var/lib/apt/lists/* \
    && fc-cache -f

# Le moteur, à une version figée : une vidéo se refait à l'identique.
# ffmpeg et ffprobe sont ceux avec lesquels le moteur a été essayé
# (ffmpeg 7.0.2) : celui de Debian 12 est plus ancien.
RUN npm install -g hyperframes@0.10.44 puppeteer-core@25.19.0 \
        ffmpeg-static@5.3.0 ffprobe-static@3.1.0 \
    && ln -s /usr/local/lib/node_modules/ffmpeg-static/ffmpeg /usr/local/bin/ffmpeg \
    && ln -s /usr/local/lib/node_modules/ffprobe-static/bin/linux/x64/ffprobe \
        /usr/local/bin/ffprobe \
    && ffmpeg -version | head -n 1 \
    && hyperframes browser ensure

# L'alignement de la voix sur le texte (modèle sous licence Apache 2.0).
# Le pip de Debian 12 (23.0.1) n'arrive pas à installer PyTorch : il est
# mis à jour d'abord (constaté sur le serveur le 29 novembre 2026).
RUN python3 -m venv /opt/atelier/venv \
    && /opt/atelier/venv/bin/pip install --no-cache-dir --upgrade pip==26.3 \
    && /opt/atelier/venv/bin/pip install --no-cache-dir \
        --index-url https://download.pytorch.org/whl/cpu \
        torch==2.5.1 torchaudio==2.5.1 \
    && /opt/atelier/venv/bin/pip install --no-cache-dir transformers==4.46.3 numpy==2.1.3

COPY bin /opt/atelier/bin
COPY sons /opt/atelier/sons
COPY exemple /opt/atelier/exemple
COPY guides /opt/atelier/guides
# Les scènes préfaites, que « assembler » empile d'après montage.json (Q144).
COPY scenes /opt/atelier/scenes
# Les commandes vont aussi dans /usr/local/bin : Serge lance chaque commande
# par un shell de connexion, qui remet le PATH de Debian. Les guides du
# moteur (son mouvement, son look, ses sous-titres, sa relecture) rejoignent
# ceux de l'atelier, à la version du moteur.
RUN chmod +x /opt/atelier/bin/* \
    && ln -s /opt/atelier/bin/* /usr/local/bin/ \
    && ln -s /usr/local/lib/node_modules/hyperframes/dist/skills/hyperframes/references \
        /opt/atelier/guides/hyperframes \
    && ln -s /usr/local/lib/node_modules/hyperframes/dist/docs /opt/atelier/guides/hyperframes-docs \
    && assembler --scenes > /dev/null \
    && aligner --prechauffe

WORKDIR /work
