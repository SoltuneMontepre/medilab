# Odoo 20.0, the official image of 26 September 2026.
ARG ODOO_IMAGE=docker.io/library/odoo@sha256:cdd83e8359b3e8c357895d476396c05021fed9975bf420f353bab25fcaed1533

FROM ${ODOO_IMAGE} AS builder

USER root

COPY --from=ghcr.io/astral-sh/uv:0.12.17 /uv /bin/uv
COPY ./src/core/pyproject.toml ./src/core/uv.lock /tmp/core/

RUN uv export --directory /tmp/core --frozen --no-dev \
        --output-file /tmp/requirements.txt \
    && uv pip install --python /usr/bin/python3 --no-cache --require-hashes \
        --only-binary :all: --target /opt/python-packages \
        -r /tmp/requirements.txt


FROM ${ODOO_IMAGE}

USER root

# The English and Vietnamese locales, and Courier under the legacy Ghostscript filename ReportLab looks it up by.
RUN export LC_ALL=C DEBIAN_FRONTEND=noninteractive \
    && apt-get update \
    && printf '#clear DPkg::Pre-Install-Pkgs;\n' > /tmp/apt-image-build.conf \
    && apt-get -c /tmp/apt-image-build.conf install -y --no-install-recommends locales \
    && sed -i -e 's/# en_US.UTF-8 UTF-8/en_US.UTF-8 UTF-8/' \
              -e 's/# vi_VN.UTF-8 UTF-8/vi_VN.UTF-8 UTF-8/' /etc/locale.gen \
    && locale-gen \
    && rm -f /tmp/apt-image-build.conf \
    && rm -rf /var/lib/apt/lists/* \
    && test -r /usr/share/fonts/X11/Type1/NimbusMonoPS-Regular.pfb \
    && ln -s /usr/share/fonts/X11/Type1/NimbusMonoPS-Regular.pfb /usr/share/fonts/type1/gsfonts/n022003l.pfb

ENV LANG=en_US.UTF-8 \
    LANGUAGE=en_US:en \
    LC_ALL=en_US.UTF-8 \
    PYTHONPATH=/opt/python-packages

COPY --from=builder /opt/python-packages /opt/python-packages

COPY ./src/core/modules /mnt/extra-addons
COPY ./src/core/config /etc/odoo

USER odoo
