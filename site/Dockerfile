FROM debian:13
RUN apt-get update && apt-get install -y --no-install-recommends \
      pandoc python3 make git ca-certificates \
      texlive-latex-base texlive-latex-recommended texlive-pictures texlive-fonts-recommended dvisvgm \
    && rm -rf /var/lib/apt/lists/*
