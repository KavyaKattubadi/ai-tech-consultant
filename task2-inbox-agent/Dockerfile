FROM node:22-slim
WORKDIR /app
COPY package*.json tsconfig.json ./
RUN npm install
COPY src ./src
COPY data ./data
COPY public ./public
EXPOSE 3002
CMD ["npm","start"]
