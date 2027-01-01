FROM mcr.microsoft.com/playwright:v1.66.1-noble
WORKDIR /check
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts && npm audit
COPY report.mjs ./
USER pwuser
ENTRYPOINT ["node", "report.mjs"]
