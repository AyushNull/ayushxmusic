FROM nikolaik/python-nodejs:python3.10-nodejs19

# yt-dlp needs a JavaScript runtime for YouTube (Node 19 is too old)
COPY --from=denoland/deno:bin /deno /usr/local/bin/deno

RUN rm -f /etc/apt/sources.list.d/yarn.list \
    && sed -i 's|http://deb.debian.org/debian|http://archive.debian.org/debian|g' /etc/apt/sources.list \
    && sed -i '/security.debian.org/d' /etc/apt/sources.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

COPY . /app/
WORKDIR /app/

RUN pip3 install --no-cache-dir -U pip \
    && pip3 install --no-cache-dir -r requirements.txt

EXPOSE 8080
EXPOSE 10000

CMD ["bash", "start"]
