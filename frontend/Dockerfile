FROM node:24.15.0-bookworm-slim
WORKDIR /home/node
COPY --chown=node:node package*.json ./
USER node
RUN npm ci
COPY --chown=node:node . .
CMD ["npm","run","dev","--","--host","0.0.0.0"]
