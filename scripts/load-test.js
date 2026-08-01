import http from "k6/http";
import { check, sleep } from "k6";
export const options={scenarios:{candidates:{executor:"ramping-vus",stages:[{duration:"30s",target:25},{duration:"2m",target:100},{duration:"30s",target:0}]}},thresholds:{http_req_failed:["rate<0.01"],http_req_duration:["p(95)<750"]}};
const base=__ENV.API_URL||"http://localhost:8000/api/v1";
export default function(){const login=http.post(`${base}/auth/login`,JSON.stringify({identifier:__ENV.STUDENT_ID||"student@example.com",password:__ENV.STUDENT_PASSWORD,portal:"student"}),{headers:{"Content-Type":"application/json"}});check(login,{"login accepted":r=>r.status===200});sleep(1);}
