FROM node:22-alpine
WORKDIR /workspace
COPY package.json package-lock.json* ./
COPY apps/admin/package.json apps/admin/package.json
COPY apps/student/package.json apps/student/package.json
COPY packages packages
RUN npm install
COPY apps/admin apps/admin
EXPOSE 5173
CMD ["npm", "run", "dev", "-w", "@exam/admin"]
